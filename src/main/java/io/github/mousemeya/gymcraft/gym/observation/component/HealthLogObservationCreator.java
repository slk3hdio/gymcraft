package io.github.mousemeya.gymcraft.gym.observation.component;

import java.util.List;
import java.util.Map;
import java.util.Set;

import net.minecraft.world.entity.Mob;

import io.github.mousemeya.gymcraft.gym.ComponentOptionAware;
import io.github.mousemeya.gymcraft.gym.env.ResetOptionValues;
import io.github.mousemeya.gymcraft.gym.health.DamageLog;
import io.github.mousemeya.gymcraft.gym.observation.AbstractObservationComponentCreator;
import io.github.mousemeya.gymcraft.gym.observation.ObservationComponentFactory;
import io.github.mousemeya.gymcraft.gym.observation.proto.ProtoDamageRecord;
import io.github.mousemeya.gymcraft.gym.observation.proto.ProtoHealthLog;
import io.github.mousemeya.gymcraft.gym.space.FieldConstraint;
import io.github.mousemeya.gymcraft.gym.space.McSpace;
import io.github.mousemeya.gymcraft.gym.space.MessageSpace;
import io.github.mousemeya.gymcraft.registry.ModAttachments;

/**
 * 生命日志观测组件 —— 返回 agent 自上次观测以来受到的伤害记录（{@code gymcraft:health_log}）。
 * <p>
 * 数据源是挂在 Mob 附件上的 {@link DamageLog}：附件由本组件在每次观测时懒创建
 * （新实体在首个观测处重建空日志），{@code DamageLogHooks} 从
 * {@code LivingDamageEvent.Post} 写入已存在的日志。组件语义为增量消费：每次 create
 * 取出并清空上次观测之后的新增记录，无新伤害时返回空列表；reset 替换实体后日志归零，
 * 首个观测必为空。单次返回条数上限可在环境构造期经 {@link #setMaxRecords} 覆盖，
 * 超出上限保留最新记录。将来扩展回血记录时在同一 proto 消息内追加字段。
 * </p>
 */
public class HealthLogObservationCreator extends AbstractObservationComponentCreator<ProtoHealthLog> {
    /** 默认单次观测返回的伤害条数上限。 */
    public static final int DEFAULT_MAX_RECORDS = 16;
    /** reset options 支持的参数键。 */
    private static final Set<String> OPTION_KEYS = Set.of("max_records");

    /** 当前环境实例的单次返回条数上限。 */
    private int maxRecords = DEFAULT_MAX_RECORDS;

    /** 创建使用默认返回上限的观测生成器。 */
    public HealthLogObservationCreator() {
    }

    /** 返回该观测对应的 protobuf 类型。 */
    @Override
    public Class<ProtoHealthLog> protoType() {
        return ProtoHealthLog.class;
    }

    /** 返回默认结果空间。 */
    @Override
    public McSpace<ProtoHealthLog> defaultSpace() {
        return buildSpace(DEFAULT_MAX_RECORDS);
    }

    /**
     * 设置单次观测返回的伤害条数上限并同步重建观测空间。
     *
     * @param maxRecords 新的上限（必须为正；超出伤害日志附件容量的部分自然取不到）
     */
    public void setMaxRecords(int maxRecords) {
        if (maxRecords <= 0) {
            throw new IllegalArgumentException("max_records must be positive, got: " + maxRecords);
        }
        this.maxRecords = maxRecords;
        this.setSpace(buildSpace(maxRecords));
    }

    @Override
    public Set<String> optionKeys() {
        return OPTION_KEYS;
    }

    /** 应用 reset options 参数覆盖：{@code max_records}（正整数，重建观测空间）。 */
    @Override
    public void applyOptions(Map<String, Object> options) {
        ComponentOptionAware.rejectUnknownKeys(this.getClass().getSimpleName(), OPTION_KEYS, options);
        if (options.containsKey("max_records")) {
            this.setMaxRecords(ResetOptionValues.intValue(options, "max_records"));
        }
    }

    /** 从 Mob 附件取出上次观测以来的新增伤害记录（读后清空）。 */
    @Override
    public ProtoHealthLog create(Mob mob) {
        // 数据源由本组件观测时懒创建：reset/跨维度换出的新实体在首个观测处重建空日志；
        // 事件钩子经 hasData 守卫只写已存在的日志，野生实体不会建立附件
        List<DamageLog.DamageEntry> entries = mob.getData(ModAttachments.DAMAGE_LOG).drainNew();
        var builder = ProtoHealthLog.newBuilder();
        // 观测间隔内的记录超出上限时丢弃最旧，保留最新的 maxRecords 条
        int from = Math.max(0, entries.size() - this.maxRecords);
        for (int i = from; i < entries.size(); i++) {
            DamageLog.DamageEntry entry = entries.get(i);
            var record = ProtoDamageRecord.newBuilder()
                .setGameTick(entry.gameTick())
                .setHealthDamage(entry.healthDamage())
                .setOriginalDamage(entry.originalDamage())
                .setDamageType(entry.damageType())
                .setSourceEntityType(entry.sourceEntityType())
                .setSourceEntityId(entry.sourceEntityId())
                .setDirectEntityType(entry.directEntityType());
            // 肇事者名称（受伤时刻捕获，如有）：无名称不设置
            if (!entry.sourceEntityName().isEmpty()) {
                record.setSourceEntityName(entry.sourceEntityName());
            }
            builder.addDamageRecords(record);
        }
        return builder.build();
    }

    /** 构造与指定条数上限匹配的观测空间（条数上限落在 damage_records 的长度约束上）。 */
    private static MessageSpace<ProtoHealthLog> buildSpace(int maxRecords) {
        return MessageSpace.<ProtoHealthLog>builder(ProtoHealthLog.getDescriptor())
            .repeated("damage_records", new FieldConstraint.Nested(MessageSpace.of(ProtoDamageRecord.getDescriptor())), maxRecords)
            .build();
    }

    /** 观测工厂 —— 为每个环境创建独立配置的生成器。 */
    public static final class Factory implements ObservationComponentFactory<ProtoHealthLog, HealthLogObservationCreator> {
        /** 创建观测生成器。 */
        @Override
        public HealthLogObservationCreator create(Mob mob) {
            return new HealthLogObservationCreator();
        }

        /** 返回工厂创建的生成器运行时类型。 */
        @Override
        public Class<HealthLogObservationCreator> componentType() {
            return HealthLogObservationCreator.class;
        }
    }
}
