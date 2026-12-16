import "./globals.css";
export const metadata = { title: "Undercut, your AI race engineer" };
export default function Layout({ children }: { children: React.ReactNode }) {
  return (<html lang="en"><head><link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;700&family=Space+Mono&display=swap" /></head><body>{children}</body></html>);
}
