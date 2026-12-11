import type { Metadata } from "next";
import "./globals.css";
import "./design-system.css";
import "./aurora.css";
import "./theme-tokens.css";
import "./editorial.css";
import "./nexus.css";
import "./apex.css";
import "./ledger-3d.css";
import "./trust-report.css";
import "./workspace-refinement.css";
import "./journey.css";
import "./outcome.css";
import "./prism.css";
import ExperienceProvider from "./components/ExperienceProvider";
import {brand} from "@/content/site";
import SiteFooter from "./components/SiteFooter";
import { AuthProvider } from "@/lib/authContext";
import { WalletProvider } from "@/lib/walletContext";

export const metadata: Metadata = {
  title: { default: `${brand.name} | ${brand.company}`, template: "%s | CleanTender" },
  applicationName: "CleanTender",
  creator: "Team Horous",
  authors: [{ name: "Team Horous" }],
  description: brand.description,
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head><script dangerouslySetInnerHTML={{__html:`(function(){try{var p=localStorage.getItem("cleantender_appearance");document.documentElement.dataset.theme=p==="light"||p==="dark"?p:matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light";}catch(e){}})()`}}/></head>
      <body suppressHydrationWarning>
        <ExperienceProvider>
        <AuthProvider>
          <WalletProvider>
            <div className="product-app">{children}</div>
            <SiteFooter/>
          </WalletProvider>
        </AuthProvider>
        </ExperienceProvider>
      </body>
    </html>
  );
}
