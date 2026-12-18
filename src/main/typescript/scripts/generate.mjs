import { spawnSync } from "node:child_process";
import { mkdirSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../", import.meta.url));
const proto = join(root, "../proto");
const out = join(root, "src/generated");
const plugin = join(root, "node_modules/.bin/protoc-gen-ts_proto")
  + (process.platform === "win32" ? ".cmd" : "");

// 组件消息只通过 Any 引用，必须显式枚举，不能只编译服务入口。
const files = [];
for (const path of readdirSync(proto, { recursive: true })) {
  if (path.endsWith(".proto")) files.push(path.replaceAll("\\", "/"));
}
mkdirSync(out, { recursive: true });
const options = [
  "outputServices=grpc-js", "forceLong=bigint", "oneof=unions",
  "importSuffix=.js", "outputTypeAnnotations=static-only", "esModuleInterop=true",
  "outputJsonMethods=false", "lowerCaseServiceMethods=true",
];
const result = spawnSync("protoc", [
  "--proto_path=.", `--plugin=protoc-gen-ts_proto=${plugin}`,
  `--ts_proto_out=${out}`, `--ts_proto_opt=${options.join(",")}`, ...files.sort(),
], { cwd: proto, stdio: "inherit" });
if (result.error) throw result.error;
process.exitCode = result.status ?? 1;
