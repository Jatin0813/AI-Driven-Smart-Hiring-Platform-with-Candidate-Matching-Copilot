import type { Metadata } from "next";
import "@fontsource-variable/dm-sans/index.css";
import "@fontsource-variable/newsreader/index.css";
import "@fontsource-variable/newsreader/wght-italic.css";
import "./base.css";
import "./welcome.css";
import "../candidate.css";
import "../staff.css";
import "../studio.css";
import "../learning.css";
import "../analytics.css";
import "../voice.css";
import "../finish.css";
export const metadata: Metadata = {
  title: "Recruitment Copilot",
  description: "Manage profiles, applications and interviews in your own recruitment workspace.",
};
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
