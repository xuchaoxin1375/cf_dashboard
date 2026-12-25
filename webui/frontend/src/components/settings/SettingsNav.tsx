import { ChevronRight } from "lucide-react";
import { useMemo, useRef, useState } from "react";
import type { KeyboardEvent } from "react";
import type { SettingsNavCategoryView } from "./types";

type Props = {
  categories: SettingsNavCategoryView[];
  activeSectionId: string | null;
  onToggleCategory: (categoryId: string) => void;
  onSelectSection: (sectionId: string) => void;
};

type TreeNode = {
  id: string;
  kind: "category" | "section";
  categoryId: string;
  sectionId?: string;
  expanded?: boolean;
  firstSectionId?: string;
};

export default function SettingsNav({
  categories,
  activeSectionId,
  onToggleCategory,
  onSelectSection,
}: Props) {
  const treeRef = useRef<HTMLDivElement>(null);
  const [focusedNodeId, setFocusedNodeId] = useState("");
  const nodes = useMemo<TreeNode[]>(() => {
    const next: TreeNode[] = [];
    for (const category of categories) {
      next.push({
        id: `cat:${category.id}`,
        kind: "category",
        categoryId: category.id,
        expanded: category.expanded,
        firstSectionId: category.sections[0]?.id,
      });
      if (category.expanded) {
        for (const section of category.sections) {
          next.push({
            id: `sec:${section.id}`,
            kind: "section",
            categoryId: category.id,
            sectionId: section.id,
          });
        }
      }
    }
    return next;
  }, [categories]);
  const activeNodeId = activeSectionId ? `sec:${activeSectionId}` : "";
  const fallbackNodeId = nodes.some((node) => node.id === activeNodeId)
    ? activeNodeId
    : (nodes[0]?.id ?? "");
  const tabbableId = nodes.some((node) => node.id === focusedNodeId)
    ? focusedNodeId
    : fallbackNodeId;

  function focusNode(nodeId: string) {
    if (!nodeId) return;
    const target = Array.from(
      treeRef.current?.querySelectorAll<HTMLElement>(
        "[data-settings-tree-node]",
      ) ?? [],
    ).find((element) => element.dataset.settingsTreeNode === nodeId);
    if (!target) return;
    setFocusedNodeId(nodeId);
    target.focus();
  }

  function handleKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    const target = event.target as HTMLElement | null;
    const nodeId = target?.dataset.settingsTreeNode;
    if (!nodeId) return;
    const index = nodes.findIndex((node) => node.id === nodeId);
    if (index < 0) return;
    const node = nodes[index];
    if (event.key === "ArrowDown") {
      event.preventDefault();
      focusNode(nodes[Math.min(nodes.length - 1, index + 1)]?.id ?? nodeId);
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      focusNode(nodes[Math.max(0, index - 1)]?.id ?? nodeId);
    } else if (event.key === "Home") {
      event.preventDefault();
      focusNode(nodes[0]?.id ?? nodeId);
    } else if (event.key === "End") {
      event.preventDefault();
      focusNode(nodes[nodes.length - 1]?.id ?? nodeId);
    } else if (event.key === "ArrowRight" && node.kind === "category") {
      event.preventDefault();
      if (!node.expanded) {
        onToggleCategory(node.categoryId);
        if (node.firstSectionId) {
          const firstSectionNode = `sec:${node.firstSectionId}`;
          window.requestAnimationFrame(() => focusNode(firstSectionNode));
        }
      }
    } else if (event.key === "ArrowLeft") {
      event.preventDefault();
      if (node.kind === "section") {
        focusNode(`cat:${node.categoryId}`);
      } else if (node.expanded) {
        onToggleCategory(node.categoryId);
      }
    }
  }

  return (
    <div
      className="settings-tree"
      role="tree"
      aria-label="设置分类"
      ref={treeRef}
      onKeyDown={handleKeyDown}
    >
      {categories.map((category) => {
        const categoryNodeId = `cat:${category.id}`;
        return (
          <div className="settings-tree-group" key={category.id}>
            <button
              type="button"
              role="treeitem"
              aria-level={1}
              aria-expanded={category.expanded}
              aria-selected={false}
              className={`settings-nav-category${
                category.categoryActive ? " is-active-group" : ""
              }`}
              data-settings-tree-node={categoryNodeId}
              tabIndex={tabbableId === categoryNodeId ? 0 : -1}
              onFocus={() => setFocusedNodeId(categoryNodeId)}
              onClick={() => onToggleCategory(category.id)}
            >
              <ChevronRight
                size={14}
                className={`settings-nav-chevron${
                  category.expanded ? " is-expanded" : ""
                }`}
                aria-hidden="true"
              />
              <span className="settings-nav-label">{category.title}</span>
              <span
                className="settings-nav-count"
                aria-label={`${category.count} 项设置`}
              >
                ({category.count})
              </span>
            </button>
            {category.expanded && category.sections.length > 0 && (
              <div className="settings-tree-children" role="group">
                {category.sections.map((section) => {
                  const sectionNodeId = `sec:${section.id}`;
                  return (
                    <button
                      type="button"
                      role="treeitem"
                      aria-level={2}
                      aria-selected={section.selected}
                      aria-current={section.selected ? "true" : undefined}
                      className={`settings-nav-section${
                        section.selected ? " is-selected" : ""
                      }`}
                      data-settings-tree-node={sectionNodeId}
                      data-settings-section-id={section.id}
                      tabIndex={tabbableId === sectionNodeId ? 0 : -1}
                      onFocus={() => setFocusedNodeId(sectionNodeId)}
                      onClick={() => onSelectSection(section.id)}
                    >
                      <span className="settings-nav-label">{section.title}</span>
                      {section.showCount && (
                        <span
                          className="settings-nav-count"
                          aria-label={`${section.count} 项设置`}
                        >
                          ({section.count})
                        </span>
                      )}
                    </button>
                  );
                })}
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}
