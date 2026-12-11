import type { ReactNode } from "react";

// Small, dependency-free outline icon set; decorative icons never replace accessible labels.
const paths: Record<string, ReactNode> = {
  participation: <><rect x="4" y="4" width="16" height="17" rx="2"/><path d="M8 9h8m-8 4h8m-8 4h5"/></>,
  bookmark: <path d="M6 3h12v18l-6-4-6 4z"/>,
  clarifications: <><path d="M4 4h16v12H9l-5 4z"/><path d="M8 8h8m-8 4h5"/></>,
  contracts: <><rect x="4" y="4" width="16" height="17" rx="2"/><path d="M8 8h8m-8 4h8m-8 4h4"/></>,
  payments: <><rect x="3" y="6" width="18" height="13" rx="2"/><path d="M3 10h18m-14 5h4"/></>,
  outcomes: <><path d="M8 3h8v5a4 4 0 0 1-8 0zM8 5H4v2a4 4 0 0 0 4 4m8-6h4v2a4 4 0 0 1-4 4m-4 1v7m-4 0h8"/></>,
  notifications: <><path d="M18 8a6 6 0 0 0-12 0v6l-2 3h16l-2-3zM10 21h4"/></>,
  overview: <><rect x="3" y="3" width="7" height="7" rx="1.4"/><rect x="14" y="3" width="7" height="7" rx="1.4"/><rect x="3" y="14" width="7" height="7" rx="1.4"/><rect x="14" y="14" width="7" height="7" rx="1.4"/></>,
  tenders: <><rect x="4" y="3" width="16" height="18" rx="2"/><path d="M8 8h8M8 12h8M8 16h5"/></>,
  actions: <><path d="M9 3h6l1 3h4v15H4V6h4z"/><path d="m8 13 2 2 5-5"/></>,
  accounts: <><circle cx="9" cy="8" r="3"/><path d="M3 20v-2a6 6 0 0 1 12 0v2M16 5a3 3 0 0 1 0 6m1 3a5 5 0 0 1 4 5v1"/></>,
  automation: <><path d="M3 12h4l3-8 4 16 3-8h4"/></>,
  activity: <><path d="M4 18V6m0 12h16M8 14l4-5 4 3 4-7"/></>,
  approvals: <><path d="m12 3 8 4v5c0 5-4 8-8 10-4-2-8-5-8-10V7z"/><path d="m8 12 3 3 5-6"/></>,
  receipts: <><path d="M6 3h12v18l-3-2-3 2-3-2-3 2zM9 8h6m-6 4h6"/></>,
  plus: <path d="M12 5v14M5 12h14"/>,
  arrow: <path d="M4 12h15m-6-6 6 6-6 6"/>,
  external: <path d="M13 5h6v6m0-6-9 9M9 5H5v14h14v-4"/>,
  refresh: <><path d="M20 11a8 8 0 1 0-2 7M20 4v7h-7"/></>,
  search: <><circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 5 5"/></>,
  menu: <path d="M4 6h16M4 12h16M4 18h16"/>,
  close: <path d="m6 6 12 12M18 6 6 18"/>,
  wallet: <><rect x="3" y="5" width="18" height="14" rx="2"/><path d="M21 10h-5a2 2 0 0 0 0 4h5"/></>,
  lock: <><rect x="5" y="10" width="14" height="11" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3"/></>,
};
export default function UiIcon({name,size=20}:{name:string;size?:number}) {
  return <svg aria-hidden="true" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" className="ui-icon">{paths[name]??paths.overview}</svg>;
}
