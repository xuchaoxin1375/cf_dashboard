import type { ReactNode } from "react";

export type SettingsItemModel = {
  id: string;
  title: string;
  description?: string;
  keywords?: string[];
  modified?: boolean;
  control: ReactNode;
  status?: ReactNode;
  onReset?: () => void;
  resetDisabled?: boolean;
  resetTitle?: string;
};

export type SettingsSectionModel = {
  id: string;
  title: string;
  summary?: ReactNode;
  footer?: ReactNode;
  items: SettingsItemModel[];
};

export type SettingsCategoryModel = {
  id: string;
  title: string;
  sections: SettingsSectionModel[];
};

export type SettingsNavCategoryView = {
  id: string;
  title: string;
  count: number;
  expanded: boolean;
  categoryActive: boolean;
  sections: Array<{
    id: string;
    title: string;
    count: number;
    showCount: boolean;
    selected: boolean;
  }>;
};
