package io.github.mousemeya.gymcraft.gym.runtime;

import io.github.mousemeya.gymcraft.gym.ComponentFields;
import io.github.mousemeya.gymcraft.gym.action.ActionApplyResult;
import io.github.mousemeya.gymcraft.gym.action.ActionControlPolicy;
import io.github.mousemeya.gymcraft.gym.action.ActionDispatcher;
import io.github.mousemeya.gymcraft.gym.action.ActionState;
import io.github.mousemeya.gymcraft.gym.action.ActionStatus;
import io.github.mousemeya.gymcraft.gym.action.proto.ProtoMcAction;
import io.github.mousemeya.gymcraft.gym.observation.ObservationComposer;
import io.github.mousemeya.gymcraft.gym.observation.proto.ProtoMcObservation;
import io.github.mousemeya.gymcraft.gym.visualization.VisualizationService;
import net.minecraft.util.profiling.Profiler;
import net.minecraft.world.entity.Mob;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import javax.annotation.Nullable;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.CompletableFuture;

/**
 * 单个环境的动作批次执行器。
 * <p>
 * 负责批次状态、共享超时、动作间控制策略和最终摘要；调用方必须分别在实体
 * Pre/Post 阶段调用 {@link #beforeTick()} 与 {@link #afterTick()}，从而保证每个动作
 * 至少占用一个游戏 tick。
 * </p>
 */
final class ActionBatchExecutor {
    private static final Logger LOGGER = LoggerFactory.getLogger(ActionBatchExecutor.class);
    private static final int TICKS_PER_SECOND = 20;

    private final ActionDispatcher actionController;
    private final ObservationComposer observationCreator;
    private Mob mob;
    @Nullable
    private BatchExecution pendingBatch;
    // 与 AbstractMcEnv.DEFAULT_MAX_ACTIONS_PER_STEP 保持一致；<=0 表示不限制
    private int maxActionsPerStep = 9;
    private ActionControlPolicy activePolicy = ActionControlPolicy.none();
    private ActionControlPolicy betweenActionsPolicy = ActionControlPolicy.none();

    /**
     * 尚未被 tick 线程消费的 step 请求。
     *
     * @param actions 输入动作列表
     * @param timeoutSeconds 整批共享超时
     * @param future 运行时结果完成回调
     */
    record Request(
        List<ProtoMcAction> actions,
        float timeoutSeconds,
        CompletableFuture<AgentRuntime.RuntimeStepResult> future
    ) {
    }

    /** 已执行动作的索引、组件 ID 和终态。 */
    private record ExecutedAction(int index, String componentId, ActionState state) {
        /** @return 可序列化到 info JSON 的有序映射 */
        private Map<String, Object> serialize() {
            Map<String, Object> result = new LinkedHashMap<>();
            result.put("index", this.index);
            result.put("component_id", this.componentId);
            result.put("status", this.state.status().name().toLowerCase());
            result.put("description", this.state.description());
            result.put("details", this.state.details());
            return result;
        }
    }

    /** tick 线程独占的批次执行状态。 */
    private static final class BatchExecution {
        private final List<ProtoMcAction> actions;
        private final int inputCount;
        private final int timeoutTicks;
        private final float timeoutSeconds;
        private final CompletableFuture<AgentRuntime.RuntimeStepResult> future;
        private final List<ExecutedAction> executed = new ArrayList<>();
        private int nextIndex;
        private int elapsedTicks;
        private int completedCount;
        private boolean emptyNoopStarted;
        @Nullable
        private String rejectionDescription;
        @Nullable
        private ProtoMcAction activeAction;
        @Nullable
        private ActionState activeState;

        /** @param request 外部 step 请求 */
        private BatchExecution(Request request) {
            this.actions = request.actions();
            this.inputCount = request.actions().size();
            this.timeoutSeconds = request.timeoutSeconds();
            this.timeoutTicks = timeoutTicks(request.timeoutSeconds());
            this.future = request.future();
        }

        /** @return 是否仍有动作需要启动 */
        private boolean hasNextAction() {
            return this.nextIndex < this.actions.size();
        }
    }

    /**
     * 创建动作批次执行器。
     *
     * @param actionController 单动作分发器
     * @param observationCreator 最终观测生成器
     * @param mob 初始受控实体
     */
    ActionBatchExecutor(ActionDispatcher actionController, ObservationComposer observationCreator, Mob mob) {
        this.actionController = actionController;
        this.observationCreator = observationCreator;
        this.mob = mob;
    }

    /** @return 当前是否有已消费但未结束的批次 */
    boolean hasPendingBatch() {
        return this.pendingBatch != null;
    }

    /** @param mob reset 后的新受控实体 */
    void setMob(Mob mob) {
        this.mob = mob;
        this.actionController.setMob(mob);
    }

    /** @param disableVanillaAi 是否在动作间禁用原版 AI */
    void setDisableVanillaAi(boolean disableVanillaAi) {
        this.betweenActionsPolicy = disableVanillaAi
            ? ActionControlPolicy.disableVanillaAi()
            : ActionControlPolicy.none();
    }

    /** @param maxActionsPerStep 单个 step 允许的最大动作数量，<=0 表示不限制 */
    void setMaxActionsPerStep(int maxActionsPerStep) {
        this.maxActionsPerStep = maxActionsPerStep;
    }

    /**
     * 接收一个已从队列取出的请求。
     *
     * @param request 待执行批次
     */
    void accept(Request request) {
        if (this.pendingBatch != null) {
            throw new IllegalStateException("Cannot accept an action batch while another batch is running");
        }
        this.pendingBatch = new BatchExecution(request);
        if (this.maxActionsPerStep > 0 && request.actions().size() > this.maxActionsPerStep) {
            this.pendingBatch.rejectionDescription = "action count " + request.actions().size()
                + " exceeds the per-step limit of " + this.maxActionsPerStep;
        }
        try (var zone = Profiler.get().zone("runtime_logging")) {
            LOGGER.info("GymCraft runtime consume action batch entity={} count={} timeout={}",
                this.mob.getUUID(), request.actions().size(), request.timeoutSeconds());
        }
    }

    /** 在实体 Pre 阶段启动空批次 noop 或下一个动作。 */
    void beforeTick() {
        BatchExecution batch = this.pendingBatch;
        if (batch != null && batch.rejectionDescription != null) {
            this.applyControlPolicy();
            return;
        }
        if (batch != null && batch.inputCount == 0 && !batch.emptyNoopStarted) {
            batch.emptyNoopStarted = true;
        }
        if (batch != null && batch.activeAction == null && batch.hasNextAction()) {
            try (var zone = Profiler.get().zone("action_between_release")) {
                this.betweenActionsPolicy.releaseFrom(this.mob);
            }
            batch.activeAction = batch.actions.get(batch.nextIndex);
            // apply 前缓存执行前几何；瞬时动作（破坏/拾取等）的终态反馈需要它。
            try (var zone = Profiler.get().zone("action_visualization_before")) {
                VisualizationService.beforeAction(this.mob, batch.activeAction);
            }
            ActionApplyResult result;
            try (var zone = Profiler.get()
                .zone("action_apply_" + ComponentFields.actionId(batch.activeAction))) {
                result = this.actionController.apply(batch.activeAction);
            }
            batch.activeState = result.initialState();
            // apply 完成立即强制推送初始状态（绕过节流）；终态由 finishActiveAction 统一推送。
            if (!batch.activeState.isTerminal()) {
                try (var zone = Profiler.get().zone("action_visualization_initial")) {
                    VisualizationService.action(this.mob, batch.activeAction, batch.activeState, true);
                }
            }
            this.activePolicy = result.policy();
            try (var zone = Profiler.get().zone("runtime_logging")) {
                LOGGER.info("GymCraft runtime action applied entity={} index={} component={} status={}",
                    this.mob.getUUID(), batch.nextIndex, ComponentFields.actionId(batch.activeAction), batch.activeState.status());
            }
        }
        this.applyControlPolicy();
    }

    /** 在实体 Post 阶段推进当前动作，并在需要时结束批次。 */
    void afterTick() {
        BatchExecution batch = this.pendingBatch;
        if (batch != null && batch.rejectionDescription != null) {
            batch.elapsedTicks++;
            this.publish(batch, batchState(batch, ActionStatus.FAILED,
                batch.rejectionDescription, 0));
            this.applyControlPolicy();
            return;
        }
        if (batch != null && batch.inputCount == 0 && batch.emptyNoopStarted) {
            batch.elapsedTicks++;
            this.publish(batch, batchState(batch, ActionStatus.COMPLETED,
                "action batch completed as noop", -1));
        }

        batch = this.pendingBatch;
        if (batch != null && batch.activeAction != null && batch.activeState != null) {
            batch.elapsedTicks++;
            ActionState state = this.advanceActiveAction(batch);
            if (state.isTerminal()) {
                this.finishActiveAction(batch, state);
            } else {
                // 运行中动作按 2 tick 节流推送进度图形。
                VisualizationService.action(this.mob, batch.activeAction, state, false);
            }
        }

        batch = this.pendingBatch;
        if (batch != null && batch.activeAction == null && batch.hasNextAction() && this.isTimedOut(batch)) {
            this.publish(batch, batchState(batch, ActionStatus.FAILED,
                "action batch timeout", batch.nextIndex));
        }
        this.applyControlPolicy();
    }

    /**
     * 打断当前批次，并保留已经执行的逐项结果。
     *
     * @param description 中断原因
     */
    void interrupt(String description) {
        BatchExecution batch = this.pendingBatch;
        if (batch == null) {
            return;
        }
        int stoppedIndex = batch.nextIndex;
        if (batch.activeAction != null && batch.activeState != null
            && batch.activeState.status() == ActionStatus.RUNNING) {
            this.actionController.onInterrupt(batch.activeAction);
            // 中断以强制推送终态，客户端立即显示灰色中断图形。
            VisualizationService.action(this.mob, batch.activeAction, ActionState.interrupted(description), true);
            batch.executed.add(new ExecutedAction(batch.nextIndex,
                ComponentFields.actionId(batch.activeAction), ActionState.interrupted(description)));
        }
        this.activePolicy.releaseFrom(this.mob);
        this.activePolicy = ActionControlPolicy.none();
        this.publish(batch, batchState(batch, ActionStatus.INTERRUPTED, description, stoppedIndex));
    }

    /**
     * 将尚未开始的请求直接完成为中断状态。
     *
     * @param request 排队请求
     * @param description 中断原因
     */
    void completeInterrupted(Request request, String description) {
        BatchExecution batch = new BatchExecution(request);
        ActionState state = batchState(batch, ActionStatus.INTERRUPTED, description, 0);
        request.future().complete(new AgentRuntime.RuntimeStepResult(
            this.observationCreator.create(this.mob, state), state));
    }

    /** @param error 关闭运行时产生的异常 */
    void failPending(RuntimeException error) {
        BatchExecution batch = this.pendingBatch;
        if (batch == null) {
            return;
        }
        if (batch.activeAction != null && batch.activeState != null
            && batch.activeState.status() == ActionStatus.RUNNING) {
            this.actionController.onInterrupt(batch.activeAction);
        }
        batch.future.completeExceptionally(error);
        this.pendingBatch = null;
    }

    /** 释放控制策略并停止当前实体导航。 */
    void clearState() {
        this.activePolicy.releaseFrom(this.mob);
        this.betweenActionsPolicy.releaseFrom(this.mob);
        this.activePolicy = ActionControlPolicy.none();
        this.betweenActionsPolicy = ActionControlPolicy.none();
        this.mob.getNavigation().stop();
    }

    /** @param batch 当前批次 @return 推进后的动作状态 */
    private ActionState advanceActiveAction(BatchExecution batch) {
        ActionState state = batch.activeState;
        if (state.status() != ActionStatus.RUNNING) {
            return state;
        }
        if (this.isTimedOut(batch)) {
            this.actionController.onInterrupt(batch.activeAction);
            return ActionState.failed("action batch timeout", Map.of(
                "timeout_seconds", (double) batch.timeoutSeconds,
                "elapsed_ticks", batch.elapsedTicks
            ));
        }
        try (var zone = Profiler.get().zone("action_tick_" + ComponentFields.actionId(batch.activeAction))) {
            return this.actionController.tick(batch.activeAction);
        }
    }

    /** @param batch 当前批次 @return 是否已耗尽共享超时 */
    private boolean isTimedOut(BatchExecution batch) {
        return batch.timeoutTicks > 0 && batch.elapsedTicks >= batch.timeoutTicks;
    }

    /** @param batch 当前批次 @param state 当前动作终态 */
    private void finishActiveAction(BatchExecution batch, ActionState state) {
        ProtoMcAction action = batch.activeAction;
        // 终态强制推送；瞬时动作在服务端复用执行前几何，保证反馈不丢。
        VisualizationService.action(this.mob, action, state, true);
        int actionIndex = batch.nextIndex;
        batch.executed.add(new ExecutedAction(actionIndex, ComponentFields.actionId(action), state));
        this.activePolicy.releaseFrom(this.mob);
        this.activePolicy = ActionControlPolicy.none();
        batch.activeAction = null;
        batch.activeState = null;
        batch.nextIndex++;

        if (state.status() != ActionStatus.COMPLETED) {
            this.publish(batch, batchState(batch, state.status(), state.description(), actionIndex));
            return;
        }
        batch.completedCount++;
        if (!batch.hasNextAction()) {
            this.publish(batch, batchState(batch, ActionStatus.COMPLETED,
                "action batch completed", -1));
        }
    }

    /** 在 tick 线程生成观测并发布不可变运行时结果。 */
    private void publish(BatchExecution batch, ActionState state) {
        try (var zone = Profiler.get().zone("step_publish")) {
            ProtoMcObservation observation = this.observationCreator.create(this.mob, state);
            try (var futureZone = Profiler.get().zone("step_future_complete")) {
                batch.future.complete(new AgentRuntime.RuntimeStepResult(observation, state));
            }
            try (var bookkeepingZone = Profiler.get().zone("step_publish_bookkeeping")) {
                TickMetricsCollector.recordStepCompleted();
                if (this.pendingBatch == batch) {
                    this.pendingBatch = null;
                }
            }
            try (var loggingZone = Profiler.get().zone("runtime_logging")) {
                LOGGER.info("GymCraft runtime published action batch entity={} status={} completed={}/{} tick={}",
                    this.mob.getUUID(), state.status(), batch.completedCount, batch.inputCount,
                    observation.getHeader().getGameTick());
            }
        }
    }

    /**
     * 构造包含逐项明细的批次状态。
     *
     * @param batch 当前批次
     * @param status 批次终态
     * @param reason 完成或停止原因
     * @param stoppedIndex 停止索引，成功为 -1
     * @return 可写入观测 header 与 info 的状态
     */
    private static ActionState batchState(
        BatchExecution batch,
        ActionStatus status,
        String reason,
        int stoppedIndex
    ) {
        List<Map<String, Object>> actions = batch.executed.stream().map(ExecutedAction::serialize).toList();
        Map<String, Object> details = new LinkedHashMap<>();
        details.put("total_count", batch.inputCount);
        details.put("completed_count", batch.completedCount);
        details.put("stopped_index", stoppedIndex);
        details.put("actions", actions);
        String description = status == ActionStatus.COMPLETED
            ? reason + " (" + batch.completedCount + "/" + batch.inputCount + ")"
            : "action batch stopped at index " + stoppedIndex + ": " + reason;
        return new ActionState(status, description, details);
    }

    /** 根据动作生命周期应用当前策略或动作间策略。 */
    private void applyControlPolicy() {
        try (var zone = Profiler.get().zone("action_control_policy")) {
            ActionControlPolicy policy = ActionControlPolicy.none();
            BatchExecution batch = this.pendingBatch;
            boolean running = batch != null && batch.activeState != null
                && batch.activeState.status() == ActionStatus.RUNNING;
            if (!running) {
                policy.merge(this.betweenActionsPolicy);
            }
            policy.merge(this.activePolicy).applyTo(this.mob);
        }
    }

    /** @param seconds 超时秒数 @return 超时 tick 数，0 表示不限制 */
    private static int timeoutTicks(float seconds) {
        return seconds <= 0 ? 0 : Math.max(1, Math.round(seconds * TICKS_PER_SECOND));
    }
}
