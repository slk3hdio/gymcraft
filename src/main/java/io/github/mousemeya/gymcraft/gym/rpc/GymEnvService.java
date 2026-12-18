package io.github.mousemeya.gymcraft.gym.rpc;

import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ExecutionException;
import java.util.function.Supplier;

import net.minecraft.server.MinecraftServer;
import net.neoforged.neoforge.server.ServerLifecycleHooks;

import io.github.mousemeya.gymcraft.GymCraft;
import io.github.mousemeya.gymcraft.gym.EnvManager;
import io.github.mousemeya.gymcraft.gym.env.McEnv;

import io.github.mousemeya.gymcraft.gym.rpc.proto.CloseSessionRequest;
import io.github.mousemeya.gymcraft.gym.rpc.proto.CloseSessionResponse;
import io.github.mousemeya.gymcraft.gym.rpc.proto.ConnectRequest;
import io.github.mousemeya.gymcraft.gym.rpc.proto.ProtocolVersion;
import io.github.mousemeya.gymcraft.gym.rpc.proto.ConnectResponse;
import io.github.mousemeya.gymcraft.gym.rpc.proto.EnvironmentInfo;
import io.github.mousemeya.gymcraft.gym.rpc.proto.GymEnvServiceGrpc;
import io.github.mousemeya.gymcraft.gym.rpc.proto.ListEnvironmentsRequest;
import io.github.mousemeya.gymcraft.gym.rpc.proto.ListEnvironmentsResponse;
import io.github.mousemeya.gymcraft.gym.rpc.proto.ResetRequest;
import io.github.mousemeya.gymcraft.gym.rpc.proto.ResetResponse;
import io.github.mousemeya.gymcraft.gym.rpc.proto.StepRequest;
import io.github.mousemeya.gymcraft.gym.rpc.proto.StepResponse;
import io.grpc.Status;
import io.grpc.stub.StreamObserver;

/**
 * GymCraft gRPC 服务实现 —— 对应 {@code env_service.proto} 中定义的 {@code GymEnvService}.
 * <p>
 * 实现五个 RPC 端点：
 * <ul>
 *   <li>{@link #connect(ConnectRequest, StreamObserver)} —— 按实体 UUID 连接已存在的游戏内环境，创建 RPC 会话</li>
 *   <li>{@link #reset(ResetRequest, StreamObserver)} —— 重置环境至初始状态</li>
 *   <li>{@link #step(StepRequest, StreamObserver)} —— 提交动作、返回观测与奖励</li>
 *   <li>{@link #closeSession(CloseSessionRequest, StreamObserver)} —— 关闭 RPC 会话</li>
 *   <li>{@link #listEnvironments(ListEnvironmentsRequest, StreamObserver)} —— 列出所有已注册环境</li>
 * </ul>
 * 每个 {@code reset}/{@code step} 调用使用会话级别 {@link java.util.concurrent.locks.ReentrantLock}
 * 保证串行化，防止并发操作破坏环境状态。
 * </p>
 */
final class GymEnvService extends GymEnvServiceGrpc.GymEnvServiceImplBase {
    /** RPC 会话管理器，维护 session_id → 环境绑定的映射 */
    private final RpcEnvSessions sessions;

    /**
     * 构造 gRPC 服务实现。
     *
     * @param sessions 会话管理器实例（由 {@link GymCraftRpcServer} 创建并注入）
     */
    GymEnvService(RpcEnvSessions sessions) {
        this.sessions = sessions;
    }

    /**
     * {@code Connect} RPC —— 连接已存在的游戏内环境。
     * <p>
     * <strong>不创建环境</strong>，环境必须事先在游戏内通过 {@link io.github.mousemeya.gymcraft.item.EnvToolItem} 创建。
     * 从请求中解析 {@code entity_uuid}，在 {@link EnvManager} 中查找已有环境；找到则创建会话并返回：
     * <ul>
     *   <li>{@code session_id} —— 后续 RPC 调用需携带的会话标识</li>
     *   <li>{@code metadata} —— 环境元数据（如环境类型、绑定实体等）</li>
     *   <li>{@code action_space} / {@code observation_space} —— 动作/观测空间描述
     *       （结构化 proto，{@code gymcraft.gym.space.ProtoComponentSpaceSet}）；
     *       客户端据此进行动作参数的本地预检</li>
     * </ul>
     * </p>
     *
     * @param request          连接请求，含 {@code entity_uuid}
     * @param responseObserver gRPC 流式响应观察者
     */
    @Override
    public void connect(ConnectRequest request, StreamObserver<ConnectResponse> responseObserver) {
        // 不兼容的客户端不能占用实体会话。
        if (request.getProtocolVersion() != ProtocolVersion.TYPED_COMPONENTS) {
            responseObserver.onError(Status.FAILED_PRECONDITION
                    .withDescription("GymCraft protocol mismatch: expected 2, received " + request.getProtocolVersionValue())
                    .asRuntimeException());
            return;
        }
        UUID entityUuid;
        try {
            entityUuid = UUID.fromString(request.getEntityUuid());
        } catch (IllegalArgumentException e) {
            responseObserver.onError(Status.INVALID_ARGUMENT.withDescription("Invalid entity_uuid").asRuntimeException());
            return;
        }

        EnvManager.get(entityUuid).ifPresentOrElse(env -> {
            try {
                // 元数据和组件空间可能关联当前实体与组件状态，只能在服务端线程读取。
                ConnectResponse environmentData = callOnServer(() -> ConnectResponse.newBuilder()
                        .setProtocolVersion(ProtocolVersion.TYPED_COMPONENTS)
                        .setEntityUuid(entityUuid.toString())
                        .setMetadata(ProtoJson.toStruct(env.getMetadata()))
                        .setActionSpace(env.getActionSpace().toSpec())
                        .setObservationSpace(env.getObservationSpace().toSpec())
                        .build());
                // 记录 transport 远端地址，供断连时按 transport 定位会话
                RpcEnvSessions.Session session = sessions.create(
                        entityUuid, env, RemoteAddrInterceptor.REMOTE_ADDR_KEY.get());
                responseObserver.onNext(environmentData.toBuilder().setSessionId(session.id()).build());
                responseObserver.onCompleted();
            } catch (IllegalStateException e) {
                GymCraft.LOGGER.warn("Failed to connect GymCraft RPC session for entity {}", entityUuid, e);
                responseObserver.onError(Status.ALREADY_EXISTS.withDescription(e.getMessage()).asRuntimeException());
            } catch (RuntimeException e) {
                GymCraft.LOGGER.warn("Failed to connect GymCraft RPC session for entity {}", entityUuid, e);
                responseObserver.onError(Status.UNKNOWN.withDescription(e.getMessage()).asRuntimeException());
            }
        }, () -> responseObserver.onError(Status.NOT_FOUND
                .withDescription("No existing environment for entity_uuid: " + entityUuid)
                .asRuntimeException()));
    }

    /**
     * {@code Reset} RPC —— 重置环境至初始状态。
     * <p>
     * 在持有会话锁的情况下调用 {@link McEnv#reset(Integer, java.util.Map)}，
     * 将可选种子和选项传递给环境，并返回首帧观测与 info。
     * </p>
     *
     * @param request          重置请求，含 {@code session_id}、可选 {@code seed}、可选 {@code options}
     * @param responseObserver gRPC 流式响应观察者
     */
    @Override
    public void reset(ResetRequest request, StreamObserver<ResetResponse> responseObserver) {
        sessions.get(request.getSessionId()).ifPresentOrElse(session -> {
            // 瞬断重连：孤儿会话从新 transport 收到 RPC 时自动重绑定恢复活跃
            sessions.rebindIfOrphaned(session.id(), RemoteAddrInterceptor.REMOTE_ADDR_KEY.get());
            session.lock().lock();
            try {
                ResetResponse response = session.env().reset(
                        request.hasSeed() ? request.getSeed() : null,
                        ProtoJson.fromStruct(request.getOptions()));
                responseObserver.onNext(response);
                responseObserver.onCompleted();
            } catch (IllegalArgumentException e) {
                responseObserver.onError(Status.INVALID_ARGUMENT.withDescription(e.getMessage()).asRuntimeException());
            } catch (IllegalStateException e) {
                responseObserver.onError(Status.FAILED_PRECONDITION.withDescription(e.getMessage()).asRuntimeException());
            } catch (RuntimeException e) {
                responseObserver.onError(Status.UNKNOWN.withDescription(e.getMessage()).asRuntimeException());
            } finally {
                session.lock().unlock();
            }
        }, () -> responseObserver.onError(Status.NOT_FOUND.withDescription("Unknown session_id").asRuntimeException()));
    }

    /**
     * {@code Step} RPC —— 执行动作并返回下一帧观测与奖励。
     * <p>
     * 在持有会话锁的情况下调用 {@link McEnv#step(java.util.List, float)}，
     * 返回完整的 Gymnasium 五元组：{@code (observation, reward, terminated, truncated, info)}。
     * </p>
     *
     * @param request          动作请求，含 {@code session_id}、有序 actions 和共享超时
     * @param responseObserver gRPC 流式响应观察者
     */
    @Override
    public void step(StepRequest request, StreamObserver<StepResponse> responseObserver) {
        sessions.get(request.getSessionId()).ifPresentOrElse(session -> {
            // 瞬断重连：孤儿会话从新 transport 收到 RPC 时自动重绑定恢复活跃
            sessions.rebindIfOrphaned(session.id(), RemoteAddrInterceptor.REMOTE_ADDR_KEY.get());
            session.lock().lock();
            try {
                StepResponse response = session.env().step(request.getActionsList(), request.getTimeoutSeconds());
                responseObserver.onNext(response);
                responseObserver.onCompleted();
            } catch (IllegalStateException e) {
                responseObserver.onError(Status.FAILED_PRECONDITION.withDescription(e.getMessage()).asRuntimeException());
            } catch (RuntimeException e) {
                responseObserver.onError(Status.UNKNOWN.withDescription(e.getMessage()).asRuntimeException());
            } finally {
                session.lock().unlock();
            }
        }, () -> responseObserver.onError(Status.NOT_FOUND.withDescription("Unknown session_id").asRuntimeException()));
    }

    /**
     * {@code CloseSession} RPC —— 关闭 RPC 会话。
     * <p>
     * 从会话管理器中移除指定 session_id 的绑定，释放资源。
     * 环境本身保留在游戏内，不会因会话关闭而被销毁。
     * </p>
     *
     * @param request          关闭请求，含 {@code session_id}
     * @param responseObserver gRPC 流式响应观察者
     */
    @Override
    public void closeSession(CloseSessionRequest request, StreamObserver<CloseSessionResponse> responseObserver) {
        responseObserver.onNext(CloseSessionResponse.newBuilder()
                .setClosed(sessions.close(request.getSessionId()))
                .build());
        responseObserver.onCompleted();
    }

    /**
     * {@code ListEnvironments} RPC —— 列出当前所有已注册环境。
     * <p>
     * 遍历 {@link EnvManager#list()} 的只读快照，返回每个环境的实体 UUID、
     * 环境类型与活跃会话占用状态；{@code connected=true} 表示 {@code Connect}
     * 将返回 {@code ALREADY_EXISTS}。仅读 {@code getRegisterId()} 等不可变信息，
     * 不触碰环境内部状态，无需投递到服务端线程。
     * </p>
     *
     * @param request          列表请求（无参数）
     * @param responseObserver gRPC 流式响应观察者
     */
    @Override
    public void listEnvironments(ListEnvironmentsRequest request, StreamObserver<ListEnvironmentsResponse> responseObserver) {
        ListEnvironmentsResponse.Builder builder = ListEnvironmentsResponse.newBuilder();
        for (Map.Entry<UUID, McEnv> entry : EnvManager.list().entrySet()) {
            builder.addEnvironments(EnvironmentInfo.newBuilder()
                    .setEntityUuid(entry.getKey().toString())
                    .setEnvType(entry.getValue().getRegisterId())
                    .setConnected(sessions.hasActiveSession(entry.getKey()))
                    .build());
        }
        responseObserver.onNext(builder.build());
        responseObserver.onCompleted();
    }

    /** 在服务端线程读取环境状态，RPC 线程只等待不可变结果。 */
    private static <T> T callOnServer(Supplier<T> task) {
        MinecraftServer server = ServerLifecycleHooks.getCurrentServer();
        if (server == null) {
            throw new IllegalStateException("Minecraft server is not running");
        }
        try {
            return server.submit(task).get();
        } catch (InterruptedException error) {
            Thread.currentThread().interrupt();
            throw new IllegalStateException("Interrupted while reading environment on server thread", error);
        } catch (ExecutionException error) {
            Throwable cause = error.getCause();
            if (cause instanceof RuntimeException runtimeException) {
                throw runtimeException;
            }
            throw new IllegalStateException("Failed to read environment on server thread", cause);
        }
    }
}
