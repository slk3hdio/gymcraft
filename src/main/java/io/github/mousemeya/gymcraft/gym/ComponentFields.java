package io.github.mousemeya.gymcraft.gym;

import com.google.protobuf.Descriptors.Descriptor;
import com.google.protobuf.Descriptors.FieldDescriptor;
import io.github.mousemeya.gymcraft.GymCraft;
import io.github.mousemeya.gymcraft.gym.action.proto.ProtoMcAction;
import io.github.mousemeya.gymcraft.gym.observation.proto.ProtoMcObservation;
import java.util.EnumMap;
import java.util.Map;

/**
 * 在固定的协议字段与环境组件注册 ID 之间转换。
 * 环境装配时校验命名空间、字段和消息类型，避免采样时才发现注册错误。
 */
public final class ComponentFields {
    private static final String PREFIX = GymCraft.MODID + ":";

    // 动作推进和可视化每刻都要读取 ID，按分支缓存以免反复拼接字符串。
    private static final Map<ProtoMcAction.KindCase, String> ACTION_IDS = new EnumMap<>(ProtoMcAction.KindCase.class);

    static {
        for (var field : ProtoMcAction.getDescriptor().getFields()) {
            ACTION_IDS.put(ProtoMcAction.KindCase.forNumber(field.getNumber()), id(field));
        }
    }

    /** 工具类无需实例化。 */
    private ComponentFields() { }

    /** @param id 完整动作 ID @param type 控制器的消息类型 @return 校验后的动作分支 */
    public static FieldDescriptor action(String id, Descriptor type) {
        return bind(ProtoMcAction.getDescriptor(), id, type);
    }

    /** @param id 完整观测 ID @param type 生成器的消息类型 @return 校验后的观测字段 */
    public static FieldDescriptor observation(String id, Descriptor type) {
        return bind(ProtoMcObservation.getDescriptor(), id, type);
    }

    /** @param model 协议外层类型 @param id 注册 ID @param type 组件类型 @return 匹配的消息字段 */
    private static FieldDescriptor bind(Descriptor model, String id, Descriptor type) {
        var field = id.startsWith(PREFIX) ? model.findFieldByName(id.substring(PREFIX.length())) : null;
        if (field == null || field.isRepeated() || field.getJavaType() != FieldDescriptor.JavaType.MESSAGE
                || field.getMessageType() != type || field.getName().equals("header")) {
            throw new IllegalArgumentException("Invalid component binding: " + id + " -> " + type.getFullName());
        }
        return field;
    }

    /** @param field 已绑定的组件字段 @return 带命名空间的注册 ID */
    public static String id(FieldDescriptor field) {
        return PREFIX + field.getName();
    }

    /** @param action 单个动作 @return 当前分支的注册 ID，未选择或未知分支返回空串 */
    public static String actionId(ProtoMcAction action) {
        return ACTION_IDS.getOrDefault(action.getKindCase(), "");
    }
}
