import { Filter, Search, X } from "lucide-react";
import { useEffect, useId, useMemo, useRef, useState } from "react";
import type { ReactNode } from "react";
import SettingRow from "./SettingRow";
import SettingsNav from "./SettingsNav";
import type {
  SettingsCategoryModel,
  SettingsItemModel,
  SettingsNavCategoryView,
  SettingsSectionModel,
} from "./types";

type Props = {
  title?: string;
  categories: SettingsCategoryModel[];
  loading?: boolean;
  errorContent?: ReactNode;
  searchPlaceholder?: string;
  filterLabel?: string;
  filterHint?: string;
};

type MatchedSection = {
  section: SettingsSectionModel;
  items: SettingsItemModel[];
  count: number;
};

type MatchedGroup = {
  category: SettingsCategoryModel;
  sections: MatchedSection[];
  count: number;
};

function toggleSet(current: Set<string>, id: string): Set<string> {
  const next = new Set(current);
  if (next.has(id)) next.delete(id);
  else next.add(id);
  return next;
}

export default function SettingsPanel({
  title = "设置",
  categories,
  loading = false,
  errorContent = null,
  searchPlaceholder = "搜索设置",
  filterLabel = "仅显示已修改",
  filterHint = "只显示与默认值不同的设置项。",
}: Props) {
  const titleId = useId();
  const filterMenuId = useId();
  const searchRef = useRef<HTMLInputElement>(null);
  const filterWrapRef = useRef<HTMLDivElement>(null);
  const filterButtonRef = useRef<HTMLButtonElement>(null);
  const filterCheckboxRef = useRef<HTMLInputElement>(null);
  const [query, setQuery] = useState("");
  const [modifiedOnly, setModifiedOnly] = useState(false);
  const [filterOpen, setFilterOpen] = useState(false);
  const [activeSectionId, setActiveSectionId] = useState<string | null>(null);
  const [expandedCategories, setExpandedCategories] = useState<Set<string>>(
    new Set(),
  );
  const [filterCollapsed, setFilterCollapsed] = useState<Set<string>>(
    new Set(),
  );

  const allEntries = useMemo(
    () =>
      categories.flatMap((category) =>
        category.sections.map((section) => ({ category, section })),
      ),
    [categories],
  );
  const totalCount = useMemo(
    () =>
      categories.reduce(
        (sum, category) =>
          sum +
          category.sections.reduce(
            (sectionSum, section) => sectionSum + section.items.length,
            0,
          ),
        0,
      ),
    [categories],
  );
  const totalModifiedCount = useMemo(
    () =>
      categories.reduce(
        (sum, category) =>
          sum +
          category.sections.reduce(
            (sectionSum, section) =>
              sectionSum +
              section.items.filter((item) => item.modified).length,
            0,
          ),
        0,
      ),
    [categories],
  );

  const normalizedQuery = query.trim().toLowerCase();
  const tokens = normalizedQuery ? normalizedQuery.split(/\s+/) : [];
  const searchActive = tokens.length > 0;
  const filtering = searchActive || modifiedOnly;

  const matchedGroups = useMemo<MatchedGroup[]>(() => {
    const groups: MatchedGroup[] = [];
    for (const category of categories) {
      const sections: MatchedSection[] = [];
      for (const section of category.sections) {
        const items = section.items.filter((item) => {
          if (modifiedOnly && !item.modified) return false;
          if (!tokens.length) return true;
          const haystack = [
            category.title,
            section.title,
            item.title,
            item.description ?? "",
            ...(item.keywords ?? []),
          ]
            .join(" ")
            .toLowerCase();
          return tokens.every((token) => haystack.includes(token));
        });
        if (items.length > 0) {
          sections.push({ section, items, count: items.length });
        }
      }
      if (sections.length > 0) {
        groups.push({
          category,
          sections,
          count: sections.reduce((sum, entry) => sum + entry.count, 0),
        });
      }
    }
    return groups;
  }, [categories, modifiedOnly, tokens]);
  const matchedCount = matchedGroups.reduce(
    (sum, group) => sum + group.count,
    0,
  );
  const flattenedMatches = useMemo(
    () =>
      matchedGroups.flatMap((group) =>
        group.sections.flatMap((entry) =>
          entry.items.map((item) => ({
            item,
            context: `${group.category.title} › ${entry.section.title}`,
          })),
        ),
      ),
    [matchedGroups],
  );

  const firstSectionId = allEntries[0]?.section.id ?? null;
  const currentSectionId =
    activeSectionId &&
    allEntries.some((entry) => entry.section.id === activeSectionId)
      ? activeSectionId
      : firstSectionId;
  const activeEntry =
    allEntries.find((entry) => entry.section.id === currentSectionId) ??
    allEntries[0] ??
    null;
  const activeCategoryId = activeEntry?.category.id ?? null;

  useEffect(() => {
    if (firstSectionId && activeSectionId !== currentSectionId) {
      setActiveSectionId(currentSectionId);
    }
  }, [firstSectionId, activeSectionId, currentSectionId]);

  useEffect(() => {
    if (!activeCategoryId) return;
    setExpandedCategories((current) => {
      if (current.has(activeCategoryId)) return current;
      const next = new Set(current);
      next.add(activeCategoryId);
      return next;
    });
  }, [activeCategoryId]);

  useEffect(() => {
    setFilterCollapsed(new Set());
  }, [normalizedQuery, modifiedOnly]);

  useEffect(() => {
    if (!filterOpen) return;
    filterCheckboxRef.current?.focus();
    function onPointerDown(event: PointerEvent) {
      if (
        filterWrapRef.current &&
        !filterWrapRef.current.contains(event.target as Node)
      ) {
        setFilterOpen(false);
      }
    }
    function onKeyDown(event: globalThis.KeyboardEvent) {
      if (event.key === "Escape") {
        event.preventDefault();
        setFilterOpen(false);
        filterButtonRef.current?.focus();
      }
    }
    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [filterOpen]);

  function handleSelectSection(sectionId: string) {
    setActiveSectionId(sectionId);
    if (filtering) {
      setQuery("");
      setModifiedOnly(false);
      setFilterOpen(false);
    }
  }

  function handleToggleCategory(categoryId: string) {
    if (filtering) {
      setFilterCollapsed((current) => toggleSet(current, categoryId));
    } else {
      setExpandedCategories((current) => toggleSet(current, categoryId));
    }
  }

  function clearFilters(focusTarget: "search" | "filter" = "search") {
    const hadQuery = searchActive;
    setQuery("");
    setModifiedOnly(false);
    setFilterOpen(false);
    window.requestAnimationFrame(() => {
      if (focusTarget === "search" && hadQuery) searchRef.current?.focus();
      else filterButtonRef.current?.focus();
    });
  }

  const navCategories = useMemo<SettingsNavCategoryView[]>(() => {
    if (filtering) {
      return matchedGroups.map((group) => ({
        id: group.category.id,
        title: group.category.title,
        count: group.count,
        expanded: !filterCollapsed.has(group.category.id),
        categoryActive: group.sections.some(
          (entry) => entry.section.id === currentSectionId,
        ),
        sections: group.sections.map((entry) => ({
          id: entry.section.id,
          title: entry.section.title,
          count: entry.count,
          showCount: true,
          selected: entry.section.id === currentSectionId,
        })),
      }));
    }
    return categories.map((category) => {
      const count = category.sections.reduce(
        (sum, section) => sum + section.items.length,
        0,
      );
      return {
        id: category.id,
        title: category.title,
        count,
        expanded: expandedCategories.has(category.id),
        categoryActive: category.sections.some(
          (section) => section.id === currentSectionId,
        ),
        sections: category.sections.map((section) => ({
          id: section.id,
          title: section.title,
          count: section.items.length,
          showCount: false,
          selected: section.id === currentSectionId,
        })),
      };
    });
  }, [
    categories,
    currentSectionId,
    expandedCategories,
    filterCollapsed,
    filtering,
    matchedGroups,
  ]);

  const hasFallback = !loading && Boolean(errorContent) && categories.length === 0;
  const toolbarDisabled = loading || hasFallback;
  const countText = loading
    ? "正在读取设置…"
    : hasFallback
      ? ""
      : searchActive
        ? `找到 ${matchedCount} 项 / 共 ${totalCount} 项`
        : modifiedOnly
          ? `已修改 ${matchedCount} 项 / 共 ${totalCount} 项`
          : `共 ${totalCount} 项设置`;
  const bothFilters = searchActive && modifiedOnly;
  const emptyKind = bothFilters || searchActive ? "no-results" : "no-modified";
  const emptyTitle = bothFilters
    ? "没有符合搜索和筛选条件的设置"
    : searchActive
      ? "未找到匹配的设置"
      : "没有已修改的设置";
  const emptyDescription = bothFilters
    ? `没有同时匹配“${query.trim()}”且已修改的设置。`
    : searchActive
      ? `没有找到包含“${query.trim()}”的设置，请尝试其他关键词。`
      : "修改任意设置后，可在这里集中查看并恢复默认值。";
  const emptyActionLabel = bothFilters
    ? "清除搜索与筛选"
    : searchActive
      ? "清除搜索"
      : "显示全部设置";

  function renderItem(
    item: SettingsItemModel,
    context?: string,
  ): ReactNode {
    return (
      <SettingRow
        key={item.id}
        rowId={item.id}
        title={item.title}
        description={item.description}
        context={context}
        modified={item.modified}
        control={item.control}
        status={item.status}
        onReset={item.onReset}
        resetDisabled={item.resetDisabled}
        resetTitle={item.resetTitle}
      />
    );
  }

  const toolbar = (
    <header className="settings-toolbar">
      <div className="settings-search-box">
        <Search size={15} aria-hidden="true" />
        <input
          ref={searchRef}
          type="search"
          value={query}
          placeholder={loading ? "正在读取设置…" : searchPlaceholder}
          aria-label="搜索设置"
          autoComplete="off"
          spellCheck={false}
          disabled={toolbarDisabled}
          onChange={(event) => setQuery(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Escape" && query) {
              event.preventDefault();
              setQuery("");
            }
          }}
          data-settings-search
        />
        {query && !toolbarDisabled && (
          <button
            type="button"
            className="settings-search-clear"
            aria-label="清除搜索"
            title="清除搜索"
            onClick={() => {
              setQuery("");
              searchRef.current?.focus();
            }}
            data-settings-search-clear
          >
            <X size={14} aria-hidden="true" />
          </button>
        )}
        <div className="settings-filter-wrap" ref={filterWrapRef}>
          <button
            ref={filterButtonRef}
            type="button"
            className={`settings-filter-button${
              modifiedOnly ? " is-active" : ""
            }`}
            aria-label="筛选设置"
            aria-haspopup="dialog"
            aria-expanded={filterOpen}
            aria-controls={filterMenuId}
            title="筛选设置"
            disabled={toolbarDisabled}
            onClick={() => setFilterOpen((open) => !open)}
            data-settings-filter
            data-active={modifiedOnly ? "true" : "false"}
          >
            <Filter size={15} aria-hidden="true" />
          </button>
          {filterOpen && (
            <div
              id={filterMenuId}
              className="settings-filter-popover"
              role="dialog"
              aria-label="筛选设置"
            >
              <label className="settings-filter-option">
                <input
                  ref={filterCheckboxRef}
                  type="checkbox"
                  checked={modifiedOnly}
                  onChange={(event) => setModifiedOnly(event.target.checked)}
                  data-settings-filter-modified
                />
                <span>{filterLabel}</span>
                <span className="settings-filter-count">
                  ({totalModifiedCount})
                </span>
              </label>
              <p className="settings-filter-hint">{filterHint}</p>
              {filtering && (
                <button
                  type="button"
                  className="settings-filter-clear"
                  onClick={() => clearFilters("filter")}
                  data-settings-clear-filters
                >
                  清除搜索与筛选
                </button>
              )}
            </div>
          )}
        </div>
      </div>
      <div className="settings-header-row">
        <h1 className="settings-title" id={titleId}>
          {title}
        </h1>
        {countText && (
          <span
            className="settings-count"
            data-settings-count
            aria-live="polite"
          >
            {countText}
          </span>
        )}
      </div>
    </header>
  );

  let body: ReactNode;
  if (loading) {
    body = (
      <div className="settings-body is-loading">
        <div className="settings-nav settings-nav-skeleton" aria-hidden="true">
          <span className="skeleton-line skeleton-w-70" />
          <span className="skeleton-line skeleton-w-45" />
          <span className="skeleton-line skeleton-w-60" />
        </div>
        <div className="settings-content">
          <div
            className="settings-loading"
            role="status"
            aria-live="polite"
            data-settings-loading
          >
            <span className="skeleton-line skeleton-w-45" />
            <span className="skeleton-line skeleton-w-70" />
            <span className="skeleton-line skeleton-w-60" />
            <span className="skeleton-line skeleton-w-45" />
            <span className="sr-only">正在读取设置…</span>
          </div>
        </div>
      </div>
    );
  } else if (hasFallback) {
    body = (
      <div className="settings-body is-fallback">
        <div className="settings-content">
          <div className="settings-fallback">{errorContent}</div>
        </div>
      </div>
    );
  } else if (allEntries.length === 0) {
    body = (
      <div className="settings-body is-fallback">
        <div className="settings-content">
          <div className="settings-empty-state" role="status">
            <h2>暂无可配置的设置</h2>
          </div>
        </div>
      </div>
    );
  } else if (filtering && matchedCount === 0) {
    body = (
      <div className="settings-body is-fallback">
        <div className="settings-content">
          <div
            className="settings-empty-state"
            role="status"
            data-settings-empty={emptyKind}
          >
            <h2>{emptyTitle}</h2>
            <p>{emptyDescription}</p>
            <button
              type="button"
              className="button ghost"
              onClick={() => clearFilters("search")}
              data-settings-empty-action
            >
              {emptyActionLabel}
            </button>
          </div>
        </div>
      </div>
    );
  } else {
    body = (
      <div className="settings-body">
        {!filtering && (
          <div className="settings-mobile-nav" data-settings-mobile-nav>
            <label htmlFor="settings-mobile-category">
              <span>设置分类</span>
              <select
                id="settings-mobile-category"
                value={currentSectionId ?? ""}
                onChange={(event) => handleSelectSection(event.target.value)}
                data-settings-nav-select
              >
                {categories.flatMap((category) =>
                  category.sections.map((section) => (
                    <option key={section.id} value={section.id}>
                      {category.title} / {section.title}（
                      {section.items.length} 项）
                    </option>
                  )),
                )}
              </select>
            </label>
          </div>
        )}
        <nav
          className="settings-nav"
          aria-label="设置分类"
          data-settings-category-nav
        >
          <SettingsNav
            categories={navCategories}
            activeSectionId={currentSectionId}
            onToggleCategory={handleToggleCategory}
            onSelectSection={handleSelectSection}
          />
        </nav>
        <div className="settings-content" data-settings-content>
          <div className="settings-content-inner">
            {filtering ? (
              <>
                <header className="settings-search-head">
                  <h2>{searchActive ? "搜索结果" : "已修改的设置"}</h2>
                  <p>
                    {searchActive
                      ? `找到 ${matchedCount} 项设置${
                          modifiedOnly ? "（仅已修改）" : ""
                        }`
                      : `已修改 ${matchedCount} 项设置`}
                  </p>
                </header>
                <div
                  className="settings-items settings-search-results"
                  data-settings-search-results
                >
                  {flattenedMatches.map(({ item, context }) =>
                    renderItem(item, context),
                  )}
                </div>
              </>
            ) : (
              activeEntry && (
                <>
                  <h2 className="settings-category-title">
                    {activeEntry.category.title}
                  </h2>
                  <section
                    className="settings-section"
                    aria-labelledby={`${titleId}-section`}
                    data-settings-section={activeEntry.section.id}
                  >
                    <h3
                      className="settings-section-title"
                      id={`${titleId}-section`}
                    >
                      {activeEntry.section.title}
                    </h3>
                    {activeEntry.section.summary && (
                      <div className="settings-section-summary">
                        {activeEntry.section.summary}
                      </div>
                    )}
                    {activeEntry.section.items.length > 0 ? (
                      <div className="settings-items">
                        {activeEntry.section.items.map((item) =>
                          renderItem(item),
                        )}
                      </div>
                    ) : (
                      <p className="settings-section-empty">该分组暂无设置项。</p>
                    )}
                    {activeEntry.section.footer && (
                      <div className="settings-section-footer">
                        {activeEntry.section.footer}
                      </div>
                    )}
                  </section>
                </>
              )
            )}
          </div>
        </div>
      </div>
    );
  }

  return (
    <section
      className={`settings-workspace${loading ? " is-loading" : ""}`}
      aria-labelledby={titleId}
      data-settings-panel
    >
      {toolbar}
      {body}
    </section>
  );
}
