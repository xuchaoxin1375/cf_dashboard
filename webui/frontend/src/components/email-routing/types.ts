export type EmailRoutingQuery<T> = {
  data?: T;
  error: unknown;
  isError: boolean;
  isLoading: boolean;
  isFetching: boolean;
  refetch: () => Promise<unknown>;
};

export type EmailRoutingTarget = {
  email: string;
  exists: boolean;
  verified: boolean;
  isAccountEmail: boolean;
};

export type TargetEnsureResult = {
  email: string;
  verified: boolean;
  exists: boolean;
  created: boolean;
  message: string;
};
