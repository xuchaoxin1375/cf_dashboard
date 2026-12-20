import {
  Asterisk,
  FileJson,
  Globe2,
  Plus,
  RefreshCw,
  ShieldAlert,
  SlidersHorizontal,
  Trash2,
} from "lucide-react";
import type { ActionMode } from "../../types";

export const ACTION_CARDS: {
  mode: ActionMode;
  title: string;
  copy: string;
  icon: typeof RefreshCw;
  tone?: "danger";
}[] = [
  {
    mode: "update",
    title: "更新记录内容",
    copy: "把选中的 A / AAAA / CNAME 指向新内容",
    icon: RefreshCw,
  },
  {
    mode: "set_attrs",
    title: "设置代理 / TTL",
    copy: "批量改代理状态与 TTL，不改内容",
    icon: SlidersHorizontal,
  },
  {
    mode: "delete_wildcard",
    title: "删除通配符记录",
    copy: "清理名称以 * 开头的记录",
    icon: Asterisk,
    tone: "danger",
  },
  {
    mode: "delete_ip",
    title: "删除指向指定 IP",
    copy: "清理指向旧服务器 IP 的 A / AAAA",
    icon: Trash2,
    tone: "danger",
  },
  {
    mode: "add",
    title: "添加域名或记录",
    copy: "新建 zone，或向当前域名写入记录",
    icon: Plus,
  },
  {
    mode: "export",
    title: "导出 / 备份",
    copy: "导出 JSON / BIND，或生成变更前快照",
    icon: FileJson,
  },
  {
    mode: "provision",
    title: "域名配置向导",
    copy: "DNS + 激活 + 邮箱 + SSL + 安全",
    icon: Globe2,
  },
  {
    mode: "delete_zone",
    title: "清空或删除域名",
    copy: "清空解析，或彻底删除 zone",
    icon: ShieldAlert,
    tone: "danger",
  },
];
