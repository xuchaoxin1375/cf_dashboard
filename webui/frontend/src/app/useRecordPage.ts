import { useMemo } from "react";
import type {
  DnsRecord,
  RecordFilters,
  RecordsBootstrap,
  RecordsPageData,
} from "../types";
import { matchesRecordConditions } from "../shared/recordFilterSpec";

export function useRecordPage({
  allRecords,
  filters,
  recordsMode,
  bootstrapData,
  serverData,
}: {
  allRecords: DnsRecord[];
  filters: RecordFilters;
  recordsMode: "local" | "server";
  bootstrapData: RecordsBootstrap | undefined;
  serverData: RecordsPageData | undefined;
}) {
  const filteredRecords = useMemo(() => {
    const keyword = filters.search.trim().toLowerCase();
    let rows = allRecords;
    if (filters.type !== "ALL") {
      rows = rows.filter((record) => record.type.toUpperCase() === filters.type);
    }
    if (filters.proxied === "proxied") {
      rows = rows.filter((record) => record.proxied);
    } else if (filters.proxied === "dnsonly") {
      rows = rows.filter((record) => !record.proxied);
    }
    if (keyword) {
      rows = rows.filter((record) =>
        [record.name, record.type, record.content, record.comment].some(
          (value) => value.toLowerCase().includes(keyword),
        ),
      );
    }
    if (filters.conditions.conditions.length > 0) {
      rows = rows.filter((record) =>
        matchesRecordConditions(record, filters.conditions),
      );
    }
    const rawSort = filters.sort.trim();
    const sortKey = rawSort.replace(/^-/, "");
    if (
      sortKey === "name" ||
      sortKey === "type" ||
      sortKey === "content"
    ) {
      const desc = rawSort.startsWith("-");
      rows = [...rows].sort((left, right) => {
        const primary = left[sortKey].localeCompare(right[sortKey], undefined, {
          numeric: true,
          sensitivity: "base",
        });
        if (primary !== 0) return desc ? -primary : primary;
        const byName = left.name.localeCompare(right.name, undefined, {
          numeric: true,
          sensitivity: "base",
        });
        if (byName !== 0) return byName;
        return left.type.localeCompare(right.type);
      });
    }
    return rows;
  }, [
    allRecords,
    filters.search,
    filters.type,
    filters.proxied,
    filters.conditions,
    filters.sort,
  ]);

  const serverPage = serverData;
  const defaultPageFilters =
    filters.search === "" &&
    filters.type === "ALL" &&
    filters.proxied === "all" &&
    filters.conditions.conditions.length === 0 &&
    filters.sort === "" &&
    filters.page === 1;
  const bootstrapPage =
    recordsMode === "server" && !serverPage && defaultPageFilters
      ? bootstrapData?.items ?? []
      : [];
  const recordsTotal =
    recordsMode === "local"
      ? filteredRecords.length
      : serverPage?.total ?? bootstrapData?.total ?? 0;
  const pageCount = Math.max(
    1,
    Math.ceil(recordsTotal / Math.max(1, filters.perPage)),
  );
  const currentPage = Math.min(Math.max(1, filters.page), pageCount);
  const recordPage = {
    items:
      recordsMode === "local"
        ? filteredRecords.slice(
            (currentPage - 1) * filters.perPage,
            currentPage * filters.perPage,
          )
        : serverPage?.items ?? bootstrapPage,
    total: recordsTotal,
    page: currentPage,
    perPage: filters.perPage,
  };

  return { bootstrapPage, pageCount, recordPage, filteredRecords };
}
