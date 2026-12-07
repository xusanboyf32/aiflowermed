// Backend javoblari shakli (app/auth/schemas.py, app/chat/... bilan bir xil)

export interface User {
  id: string;
  username: string;
  first_name: string | null;
  last_name: string | null;
  phone: string | null;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: "bearer";
  expires_in: number;
  user: User;
}

export interface Usage {
  limit: number;
  used: number;
  remaining: number;
  resets_at: string;
}

export interface UnreadCount {
  count: number;
}
