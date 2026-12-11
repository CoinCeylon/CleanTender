"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import SiteHeader from "../components/SiteHeader";
import PageHeader from "../components/PageHeader";
import { listTenders, request, type Tender } from "@/lib/api";

const ada = (value: number) => (value / 1e6).toLocaleString(undefined, { maximumFractionDigits: 6 });

/** Public, read-only record of published awards; no demo figures or private drafts. */
export default function TransparencyPage() {
  const [rows, setRows] = useState<Tender[] | null>(null);
  const [summary,setSummary]=useState<{awards:number;completed:number;budget_difference_lovelace:number}|null>(null);
  const [status,setStatus]=useState<"awarded"|"completed">("awarded");
  const [offset,setOffset]=useState(0);
  const [query,setQuery]=useState("");
  const [error, setError] = useState("");
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    let active = true;
    setError("");
    Promise.all([listTenders({status,offset,query,limit:25}),request<{awards:number;completed:number;budget_difference_lovelace:number}>("/public/award-summary")])
      .then(([records, totals]) => { if (active) {setRows(records);setSummary(totals);} })
      .catch(e => { if (active) setError(e instanceof Error ? e.message : "Could not load public awards."); });
    return () => { active = false; };
  }, [revision,status,offset,query]);

  return <><SiteHeader/><main className="container page">
    <PageHeader eyebrow="PUBLIC RECORD · TESTNET" title="Procurement transparency" intro="Explore published awards, budget differences and the associated on-chain records. Every figure below comes from the application database."/>
    <button className="dash-secondary" onClick={() => setRevision(v => v + 1)}>Refresh records</button>
    {error && <p className="err" role="alert">{error} {rows && "Previous results may be stale."}</p>}
    {!rows && !error && <p role="status">Loading published awards…</p>}
    {rows && <><div className="dash-stats" style={{marginTop:20}}>
      <div className="card" style={{padding:20}}><small>Recorded awards</small><h2>{summary?.awards??"—"}</h2></div>
      <div className="card" style={{padding:20}}><small>Completed</small><h2>{summary?.completed??"—"}</h2></div>
      <div className="card" style={{padding:20}}><small>Budget difference (not refund confirmation)</small><h2>{summary?ada(summary.budget_difference_lovelace):"—"} ADA</h2></div>
    </div><p className="muted sm">Totals cover all recorded awards with a winning bid. Database entries are not independent cryptographic proofs; inspect the transaction links and milestone history for verification.</p>
    <div className="nexus-toolbar"><label>Search awards<input value={query} onChange={e=>{setQuery(e.target.value);setOffset(0);}} placeholder="Tender title or category"/></label><label>Status<select value={status} onChange={e=>{setStatus(e.target.value as "awarded"|"completed");setOffset(0);}}><option value="awarded">Awarded</option><option value="completed">Completed</option></select></label></div>{rows.length ? <div className="dash-table-wrap"><table className="dash-table"><thead><tr><th>Tender</th><th>Budget</th><th>Winning bid</th><th>Status</th><th>Evidence</th></tr></thead><tbody>{rows.map(t=><tr key={t.id}>
      <td><Link className="dash-link" href={`/tenders/${t.id}`}>{t.title}</Link></td><td>{ada(t.budget_lovelace)} ADA</td><td>{t.winning_bid==null?"—":`${ada(t.winning_bid)} ADA`}</td><td><span className={`dash-status status-${t.status}`}>{t.status}</span></td>
      <td><Link className="dash-link" href={`/tenders/${t.id}/report`}>Trust report ↗</Link></td>
    </tr>)}</tbody></table></div>:<p className="callout info">No published awards yet. Try another search or status.</p>}<div className="nexus-toolbar"><button className="dash-secondary" disabled={offset===0} onClick={()=>setOffset(v=>Math.max(0,v-25))}>Previous</button><span>Page {Math.floor(offset/25)+1}</span><button className="dash-secondary" disabled={rows.length<25} onClick={()=>setOffset(v=>v+25)}>Next</button></div></>}
    
  </main></>;
}
