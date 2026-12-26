import {
  Asterisk,
  RefreshCw,
  SlidersHorizontal,
  Trash2,
} from "lucide-react";
import type { RecordActionMode } from "../../types";

export const ACTION_CARDS: {
  mode: RecordActionMode;
  title: string;
  copy: string;
  icon: typeof RefreshCw;
  tone?: "danger";
  group: "update" | "cleanup";
}[] = [
  {
    mode: "update",
    title: "更新记录内容",
    copy: "按类型或旧内容匹配，先预览再执行",
    icon: RefreshCw,
    group: "update",
  },
  {
    mode: "set_attrs",
    title: "设置代理 / TTL",
    copy: "按类型批量改代理与 TTL，先预览",
    icon: SlidersHorizontal,
    group: "update",
  },
  {
    mode: "delete_wildcard",
    title: "删除通配符记录",
    copy: "清理目标域名下 * 开头的记录",
    icon: Asterisk,
    tone: "danger",
    group: "cleanup",
  },
  {
    mode: "delete_ip",
    title: "删除指向指定 IP",
    copy: "清理目标域名下指向指定 IP 的 A / AAAA",
    icon: Trash2,
    tone: "danger",
    group: "cleanup",
  },
];
