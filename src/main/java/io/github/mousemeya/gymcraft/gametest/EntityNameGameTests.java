package io.github.mousemeya.gymcraft.gametest;

import static io.github.mousemeya.gymcraft.gametest.MenuGameTestSupport.assertTrue;
import static io.github.mousemeya.gymcraft.gametest.MenuGameTestSupport.assertEquals;

import java.util.List;
import java.util.Map;
import java.util.concurrent.atomic.AtomicReference;

import com.google.protobuf.Any;
import com.google.protobuf.InvalidProtocolBufferException;

import net.minecraft.core.BlockPos;
import net.minecraft.gametest.framework.GameTestHelper;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.Identifier;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.entity.Mob;

import io.github.mousemeya.gymcraft.GymCraft;
import io.github.mousemeya.gymcraft.gym.action.proto.ProtoMcAction;
import io.github.mousemeya.gymcraft.gym.action.proto.ProtoNoop;
import io.github.mousemeya.gymcraft.gym.env.AbstractMcEnv;
import io.github.mousemeya.gymcraft.gym.env.envs.SimpleMobEnv;
import io.github.mousemeya.gymcraft.gym.observation.proto.ProtoNearbyEntities;
import io.github.mousemeya.gymcraft.gym.observation.proto.ProtoSelfState;
import io.github.mousemeya.gymcraft.gym.rpc.proto.StepResponse;

/**
 * 实体名称观测测试 —— 验证 {@code gymcraft:self} 与 {@code gymcraft:nearby_entities}
 * 观测在实体带自定义名时输出 {@code name} 字段，无名实体该字段为空串（不设置）。
 * <p>
 * agent 的自定义名在环境构造前设置、随基线 NBT 快照跨 reset 保留；附近的命名/无名
 * 生物不参与环境状态（空区域挂载不捕获周围实体），reset 后仍在原处。
 * </p>
 */
public final class EntityNameGameTests {

    /** 禁止实例化仅包含静态 GameTest 的工具类。 */
    private EntityNameGameTests() {
    }

    /**
     * 验证 self 观测报告 agent 自定义名、nearby_entities 对命名实体携带 name
     * 且无名实体不携带。
     *
     * @param helper GameTest 辅助对象
     */
    public static void entityObservationsReportEntityNames(GameTestHelper helper) {
        Mob mob = MenuGameTestSupport.spawnAgent(helper, EntityType.HUSK, new BlockPos(5, 1, 5));
        mob.setCustomName(Component.literal("AgentName"));
        // 尸壳白天不燃，避免日光噪声；无自主 AI 不会移动
        Mob named = helper.spawnWithNoFreeWill(EntityType.HUSK, new BlockPos(2, 2, 2));
        named.setCustomName(Component.literal("Bob"));
        Mob plain = helper.spawnWithNoFreeWill(EntityType.HUSK, new BlockPos(3, 2, 3));
        TestableEnv env = new TestableEnv(
            Identifier.fromNamespaceAndPath(GymCraft.MODID, "entity_name_test"), mob);
        AtomicReference<StepResponse> stepped = new AtomicReference<>();
        AtomicReference<Throwable> failure = new AtomicReference<>();
        // 阻塞式 reset/step 只能在虚拟线程执行：GameTest 回调运行在服务端 tick 线程上
        Thread.startVirtualThread(() -> {
            try {
                env.reset(1, Map.of(AbstractMcEnv.DISABLE_VANILLA_AI_OPTION, true));
                stepped.set(step(env));
            } catch (Throwable error) {
                failure.set(error);
            }
        });
        helper.runAfterDelay(100, () -> {
            try {
                assertTrue(helper, failure.get() == null, "entity name test failed: " + failure.get());
                // self：agent 自定义名进入 name 字段（reset 同 UUID 替换经 NBT 往返保留）
                ProtoSelfState self = unpackSelf(stepped.get());
                assertEquals(helper, "AgentName", self.getName(),
                    "self observation must report the agent custom name");
                // nearby_entities：命名实体携带 name，无名实体为空串
                var entities = unpackNearby(stepped.get()).getEntitiesList();
                var namedView = entities.stream().filter(e -> e.getEntityId() == named.getId()).findFirst();
                assertTrue(helper, namedView.isPresent(), "named husk missing from nearby entities: " + entities);
                assertEquals(helper, "Bob", namedView.get().getName(), "named entity name mismatch");
                var plainView = entities.stream().filter(e -> e.getEntityId() == plain.getId()).findFirst();
                assertTrue(helper, plainView.isPresent(), "unnamed husk missing from nearby entities: " + entities);
                assertEquals(helper, "", plainView.get().getName(), "unnamed entity must not report a name");
                helper.succeed();
            } finally {
                env.close();
            }
        });
    }

    /**
     * 执行一次 noop step 获取组合观测。
     *
     * @param env 测试环境
     * @return step 响应
     */
    private static StepResponse step(AbstractMcEnv env) {
        return env.step(List.of(ProtoMcAction.newBuilder()
            .setComponentId("gymcraft:noop")
            .setPayload(Any.pack(ProtoNoop.getDefaultInstance()))
            .build()), 0.0F);
    }

    /**
     * 从 step 响应解包 self 观测组件。
     *
     * @param response step 响应
     * @return 自身状态观测
     */
    private static ProtoSelfState unpackSelf(StepResponse response) {
        try {
            return response.getObservation().getComponentsOrThrow("gymcraft:self").unpack(ProtoSelfState.class);
        } catch (InvalidProtocolBufferException error) {
            throw new IllegalStateException("failed to unpack self observation", error);
        }
    }

    /**
     * 从 step 响应解包 nearby_entities 观测组件。
     *
     * @param response step 响应
     * @return 附近实体观测
     */
    private static ProtoNearbyEntities unpackNearby(StepResponse response) {
        try {
            return response.getObservation().getComponentsOrThrow("gymcraft:nearby_entities")
                .unpack(ProtoNearbyEntities.class);
        } catch (InvalidProtocolBufferException error) {
            throw new IllegalStateException("failed to unpack nearby entities observation", error);
        }
    }

    /**
     * 暴露当前受控实体的测试环境 —— reset 会替换 Mob 实例，
     * 自定义名断言针对 reset 后的新实体（NBT 往返保留 CustomName）。
     */
    private static final class TestableEnv extends SimpleMobEnv {
        /**
         * 创建暴露当前实体的简单 Mob 环境。
         *
         * @param envTypeId 环境类型注册 ID
         * @param mob 受控 Agent
         */
        TestableEnv(Identifier envTypeId, Mob mob) {
            super(envTypeId, mob);
        }
    }
}
