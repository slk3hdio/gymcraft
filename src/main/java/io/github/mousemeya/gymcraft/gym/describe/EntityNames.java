package io.github.mousemeya.gymcraft.gym.describe;

import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.player.Player;

/**
 * 实体名称提取器 —— 观测组件共用的"名称（如有）"语义：优先取实体自定义名
 * （命名牌/指令命名），否则取真实玩家的游戏名；两者皆无返回空串，
 * 调用方据此不设置 proto 中的可选 name 字段。
 * <p>
 * 普通生物的类型译名（如 "Zombie"）不算"名称"——类型信息已由
 * {@code entity_type} 字段承载，此处不重复。
 * </p>
 */
public final class EntityNames {

    private EntityNames() {
    }

    /**
     * 提取实体名称。
     *
     * @param entity 目标实体（非空）
     * @return 自定义名或玩家游戏名；无名称时为空串
     */
    public static String nameOf(Entity entity) {
        var customName = entity.getCustomName();
        if (customName != null) {
            return customName.getString();
        }
        if (entity instanceof Player player) {
            return player.getGameProfile().name();
        }
        return "";
    }
}
