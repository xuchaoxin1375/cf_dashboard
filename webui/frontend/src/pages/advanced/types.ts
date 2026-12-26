import type {
  Account,
  Attachments,
  ResumeAttachment,
  RuntimeSettings,
  WhitelistAttachment,
} from "../../types";

export type AdvancedProps = {
  accounts: Account[];
  account: string;
  zone: string;
  attachments: Attachments;
  runtime: RuntimeSettings;
  onOpenDetail: (account: string, zone: string) => void;
  onOpenJob: (jobId: string) => void;
  onAttachmentChange: (
    kind: "whitelist" | "resume",
    value: WhitelistAttachment | ResumeAttachment | null,
  ) => void;
  onRuntimeChange: (settings: RuntimeSettings) => void;
  onNotify: (message: string) => void;
};
