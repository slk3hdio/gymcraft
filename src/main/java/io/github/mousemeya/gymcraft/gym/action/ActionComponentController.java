package io.github.mousemeya.gymcraft.gym.action;

import com.google.protobuf.Message;
import net.minecraft.world.entity.Mob;

import io.github.mousemeya.gymcraft.gym.space.McSpace;


/**
 * 动作组件接口 —— 每个 RL 动作类型的自描述单元。
 * <p>
 * 一个动作组件封装了 proto 类型、参数空间定义、采样、校验和执行逻辑。
 * 所有动作组件均通过 NeoForge 自定义注册表 {@code action_components} 注册，
 * 调度层只通过注册表 ID 分发，不硬编码任何具体动作类型。
 * </p>
 * <p>
 * 通用实现（实体支持列表、参数空间字段、默认采样等）由
 * {@link AbstractActionComponentController} 承载，具体动作继承该基类即可。
 * </p>
 * <p>
 * 每个 controller 实例绑定一个 {@link Mob}（构造时传入），{@link #apply}、{@link #tick}、
 * {@link #onInterrupt} 等均操作该绑定实体，无需每次调用传入；
 * reset 重建实体后由运行时通过 {@link #setMob(Mob)} 更新绑定。
 * </p>
 *
 * @param <T> 对应 Protobuf 消息类型，需继承 {@link com.google.protobuf.Message}
 */
public interface ActionComponentController<T extends Message> {
    /** @return 对应的 Protobuf 消息类，用于读取动作分支并校验消息类型 */
    Class<T> protoType();

    /** @return 当前控制器绑定的目标 Mob */
    Mob mob();

    /** 更新当前控制器绑定的目标 Mob（reset 重建实体后由运行时调用）。 */
    void setMob(Mob mob);

    /** @return 是否支持当前绑定的实体实例 */
    boolean supports();

    /**
     * @return 该动作参数的空间定义
     * <strong>注意：</strong> 空间的 Descriptor 必须与本组件的 proto 消息类型一致，
     * 字段约束名必须和 proto 原始字段名一致（{@link io.github.mousemeya.gymcraft.gym.space.MessageSpace}
     * Builder 在声明时校验）。
     */
    McSpace<T> defaultSpace();

    /** @return 该动作在当前环境实例中使用的参数空间（初始为 {@link #defaultSpace()}，可被环境级覆盖） */
    McSpace<T> space();

    /** 设置该动作在当前环境实例中使用的参数空间（descriptor 必须与组件 proto 类型一致）。 */
    void setSpace(McSpace<T> space);

    /** @return 动作参数的默认/安全样本 */
    T sample();

    /**
     * 校验给定参数是否通过该实例参数空间的合法性校验。
     * 默认实现委托给当前空间（Descriptor 类型识别 + 字段约束校验）。
     */
    default boolean contains(T component) {
        return this.space().contains(component);
    }

    /** 将动作应用到绑定的 Mob 实体上，并返回对应的控制策略。 */
    ActionApplyResult apply(T component) throws Exception;

    /**
     * 每 tick 回调 —— 动作处于 RUNNING 状态期间由运行时逐 tick 调用一次。
     * <p>
     * 推进持续性动作的进度（如按 tick 累计挖掘进度、推进导航），并返回当前状态；
     * 返回终态后运行时不再调用本方法。瞬时动作的 apply 直接返回终态、不会被 tick，
     * 其 tick 实现仅返回已应用终态以满足接口契约。返回的状态对象允许携带清理
     * 副作用（如释放跨 tick 会话），运行时不会将其当作纯查询重复调用。
     * </p>
     *
     * @param component 当前动作
     * @return 推进后的动作状态
     */
    ActionState tick(T component);

    /**
     * 中断回调 —— RUNNING 中的动作被新动作/重置/死亡打断时调用，用于清理跨 tick 状态。
     * 默认为空实现。
     */
    default void onInterrupt(T component) {
    }

    /**
     * 清理回调 —— reset/环境关闭时由运行时调用，在实体替换前清理本组件挂在当前绑定
     * 实体上的跨动作会话状态（菜单会话、消费会话等）。默认为空实现，
     * 与观测侧 {@code ObservationComponentCreator#clear(String)} 对称。
     *
     * @param reason 清理原因（reset / clear，用于日志）
     */
    default void clear(String reason) {
    }
}
