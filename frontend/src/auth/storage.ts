export const ACCESS_TOKEN_STORAGE_KEY = "fa26ai42.access_token";

export const readAccessToken = (): string | null => {
  const token = sessionStorage.getItem(ACCESS_TOKEN_STORAGE_KEY);
  return token?.trim() ? token : null;
};

export const writeAccessToken = (token: string): void => {
  if (!token.trim()) {
    throw new Error("Token không được để trống");
  }
  sessionStorage.setItem(ACCESS_TOKEN_STORAGE_KEY, token);
};

export const clearAccessToken = (): void => {
  sessionStorage.removeItem(ACCESS_TOKEN_STORAGE_KEY);
};
