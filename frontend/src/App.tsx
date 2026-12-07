import { Route, Routes } from "react-router";

import { GuestOnly, RequireAuth } from "@/auth/guards";
import { AppLayout } from "@/layouts/AppLayout";
import { AuthPage } from "@/pages/AuthPage";
import { ChatPage } from "@/pages/ChatPage";
import { HomePage } from "@/pages/HomePage";
import { NotFoundPage } from "@/pages/NotFoundPage";
import { ProfilePage } from "@/pages/ProfilePage";

export function App() {
  return (
    <Routes>
      <Route element={<GuestOnly />}>
        <Route path="/kirish" element={<AuthPage mode="login" />} />
        <Route path="/royxat" element={<AuthPage mode="register" />} />
      </Route>
      <Route element={<RequireAuth />}>
        <Route element={<AppLayout />}>
          <Route index element={<HomePage />} />
          <Route path="profil" element={<ProfilePage />} />
          <Route path="chat" element={<ChatPage />} />
          <Route path="chat/:id" element={<ChatPage />} />
          <Route path="*" element={<NotFoundPage />} />
        </Route>
      </Route>
    </Routes>
  );
}
