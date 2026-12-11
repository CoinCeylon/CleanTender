"use client";
import {useEffect,useState} from "react";
import QualificationPanel from "../../components/QualificationPanel";
import ParticipationStatus from "../../components/ParticipationStatus";
import Clarifications from "../../components/Clarifications";
import BookmarkButton from "../../components/BookmarkButton";
import PhaseBanner from "./PhaseBanner";
import TenderOutcomePanel from "../../components/TenderOutcomePanel";
import {reasonLabels,type TenderOutcome} from "@/lib/tenderOutcome";
import {phaseOf,visibleBidAmount} from "@/lib/tenderPresentation";
import Link from "next/link";
import RoleHelp from "../../components/RoleHelp";
import UiIcon from "../../components/UiIcon";
import {useParams} from "next/navigation";
import {useAuth} from "@/lib/authContext";

import { API_URL, getTender, listBids, listDocuments, listMilestones, downloadDocument, type Tender, type Milestone, type Bid, type TenderDocument, request } from "@/lib/api";

import BidForm from "./BidForm";
import ContractAward from "./ContractAward";
import MilestonesList from "./MilestonesList";
import PublishForm from "./PublishForm";
import RevealForm from "./RevealForm";
import MidnightBidPanel from "./MidnightBidPanel";
import CancelPanel from "./CancelPanel";
import DraftEditor from "./DraftEditor";
import PageHeader from "../../components/PageHeader";
import SiteHeader from "../../components/SiteHeader";

type ChainConfig = {
  profile?: string;
  winner_source: "database" | "midnight";
  placeholders_allowed: boolean;
  auto_open?: boolean;
  midnight_web_bidding?: boolean;
  midnight_cutoff_minutes?: number;
};

async function getChainConfig(): Promise<ChainConfig> {
  const res = await fetch(`${API_URL}/config/chain`, {cache:"no-store"});
  if(!res.ok)throw new Error("Chain configuration unavailable");
  return res.json();
}

const STEPS = ["draft", "open", "reveal", "waiting", "awarded", "execution", "completed"] as const;
const ada = (n: number) => (n / 1_000_000).toLocaleString("en-US", { maximumFractionDigits: 2 });
const when = (iso: string) => new Date(iso).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" });
const short = (h: string) => `${h.slice(0, 10)}…${h.slice(-6)}`;
const kb = (n: number) => `${Math.max(1, Math.round(n / 1024))} KB`;

type RecordedEvent = { id: number; event_type: string; chain: string; tx_hash: string | null; observed_at: string; payload?: Record<string,unknown> };
type Detail = {outcome:TenderOutcome|null;viewer:string;bidSummary:{indexed:number;revealed:number};tender:Tender;milestones:Milestone[];bids:Bid[];docs:TenderDocument[];chain:ChainConfig;events:RecordedEvent[]};
export default function TenderPage(){
  const params=useParams<{id:string}>();
  const tenderId=Number(params.id);
  const {isLoading,user}=useAuth();
  const viewer=`${user?.id??"guest"}:${user?.role??"anonymous"}`;
  const [data,setData]=useState<Detail|null>(null);
  const [error,setError]=useState("");
  const [downloadError,setDownloadError]=useState("");
  const [bidPage,setBidPage]=useState(0);
  const [bidRows,setBidRows]=useState<Bid[]|null>(null);
  const [bidError,setBidError]=useState("");
  const [view,setView]=useState("overview");
  const [focusQuestion,setFocusQuestion]=useState<number|undefined>();
  const [now,setNow]=useState(Date.now);
  useEffect(()=>{const timer=setInterval(()=>setNow(Date.now()),1000);return()=>clearInterval(timer);},[]);
  useEffect(()=>{const sync=()=>{const v=location.hash.slice(1);const focused=/^clarification-(\d+)$/.exec(v);setFocusQuestion(focused?Number(focused[1]):undefined);setView(focused?"clarifications":["overview","tender-actions","milestones","bid-list","chain-history","documents","clarifications"].includes(v)?v:"overview");};sync();window.addEventListener("hashchange",sync);return()=>window.removeEventListener("hashchange",sync);},[tenderId]);
  function selectView(v:string){setView(v);setFocusQuestion(undefined);location.hash=v;}

  useEffect(()=>{
    if(isLoading)return;
    let alive=true, running=false;
    setData(null);setError("");
    async function refresh(){
      if(running)return;running=true;
      try{
        if(!Number.isSafeInteger(tenderId)||tenderId<=0)throw new Error("Invalid tender ID");
        const tender=await getTender(tenderId);
        const [milestones,bids,docs,chain,events,bidSummary,outcome]=await Promise.all([listMilestones(tenderId),listBids(tenderId),listDocuments(tenderId),getChainConfig(),request<RecordedEvent[]>(`/tenders/${tenderId}/events`),request<{indexed:number;revealed:number}>(`/tenders/${tenderId}/bid-summary`),request<TenderOutcome>(`/tenders/${tenderId}/outcome`).catch(()=>null)]);
        if(alive){setData({viewer,tender,milestones,bids,docs,chain,events,bidSummary,outcome});setError("");}
      }catch(e){if(alive){setData(null);setError(e instanceof Error?e.message:"Unable to load tender");}}
      finally{running=false;}
    }
    const tick=()=>{void refresh();};tick();const timer=setInterval(tick,10000);window.addEventListener("cleantender:refresh-tender",tick);
    return ()=>{alive=false;clearInterval(timer);window.removeEventListener("cleantender:refresh-tender",tick);};
  },[tenderId,isLoading,viewer]);
  useEffect(()=>{setBidPage(0);setBidRows(null);setBidError("");},[tenderId,viewer]);
  useEffect(()=>{let live=true;setBidRows(null);setBidError("");if(!bidPage||view!=="bid-list")return;const load=()=>listBids(tenderId,bidPage*50,50).then(rows=>{if(live){setBidRows(rows);setBidError("")}}).catch(e=>{if(live)setBidError(e.message)});void load();const timer=setInterval(load,10000);return()=>{live=false;clearInterval(timer)}},[tenderId,viewer,bidPage,view]);
  if(!data || data.viewer!==viewer || data.tender.id!==tenderId || isLoading)return <><SiteHeader/><main className="container page"><PageHeader title="Tender details" intro={error||"Loading tender…"}/>{error&&<button className="btn" onClick={()=>window.dispatchEvent(new Event("cleantender:refresh-tender"))}>Retry</button>}</main></>;
  if(data.tender.status==="draft"&&!(user?.role==="admin"||user?.id===data.tender.creator_id))return <><SiteHeader/><main className="container page"><p className="err">This draft is private.</p></main></>;
  const {tender,milestones,bids,docs,chain,events,bidSummary,outcome}=data;
  const listedBids=bidPage?bidRows??[]:bids;
  const publication=events.find(e=>e.event_type==="tender_published"&&e.tx_hash===tender.escrow_tx);
  const hasRealReferences=publication?.payload?.placeholder_escrow===false&&publication?.payload?.placeholder_contract===false;
  const onMidnight = chain.winner_source === "midnight";
  // Midnight mode with website bidding: vendors seal in the browser, the platform records on Midnight.
  const webMidnight = onMidnight && Boolean(chain.midnight_web_bidding);
  const cutoff = chain.midnight_cutoff_minutes ?? 10;



  // The worker updates the status every few seconds, so go by the deadlines themselves.
  const phase=phaseOf(tender,now);
  const step=STEPS.indexOf(phase==="awarded"?"execution":phase as (typeof STEPS)[number]);
  const biddingClosed = now >= new Date(tender.bidding_end).getTime();
  const revealClosed = now >= new Date(tender.reveal_end).getTime();
  const canBid = tender.status === "open" && !biddingClosed;
  const canReveal = ["open", "reveal"].includes(tender.status) && biddingClosed && !revealClosed;
  const awaitingWinner = phase === "waiting";
  // The API also enforces this boundary; never show stored prices during bidding.
  const publicBids = listedBids.map(b => ({...b, revealed_amount: visibleBidAmount(b,tender,now)}));
  const revealedCount = biddingClosed?bidSummary.revealed:0;
  const isVendor = user?.role === "vendor";

  const ownBuyer=user?.role==="buyer"&&user.id===tender.creator_id;
  const assignedAuditor=user?.role==="auditor"&&tender.assigned_auditor_id===user.id;
  const published=tender.status!=="draft"&&!(tender.status==="cancelled"&&!tender.escrow_tx&&!tender.midnight_contract);
  const hasActions=ownBuyer||isVendor;
  const activeView=(view==="tender-actions"&&!hasActions)||(view==="clarifications"&&tender.status==="draft")?"overview":view;
  const nextAction=tender.status==="cancelled"?"Review activity":tender.status==="draft"&&ownBuyer?"Review and publish":isVendor&&canBid?"Submit a sealed bid":isVendor&&canReveal?"Reveal your bid":tender.status==="awarded"&&(ownBuyer||assignedAuditor)?"Review milestones":"View bids";
  const nextView=tender.status==="cancelled"?"chain-history":tender.status==="awarded"&&(ownBuyer||assignedAuditor)?"milestones":(ownBuyer&&tender.status==="draft")||(isVendor&&(canBid||canReveal))?"tender-actions":"bid-list";
  const tabs=[{id:"overview",label:"Overview",icon:"overview"},{id:"tender-actions",label:ownBuyer?"Manage tender":"Bid actions",icon:"actions"},{id:"bid-list",label:`Bids (${bidSummary.indexed})`,icon:"lock"},{id:"milestones",label:"Milestones",icon:"approvals"},{id:"clarifications",label:"Clarifications",icon:"clarifications"},{id:"documents",label:`Documents (${docs.length})`,icon:"tenders"},{id:"chain-history",label:"Activity",icon:"activity"}];
  return (
    <>
    <SiteHeader />
    <main className="container page tender-detail">
      <PageHeader
        back={{ href: user?`/dashboard/${user.role}#${user.role==="vendor"?"participation":"tenders"}`:"/tenders", label: user?"Back to workspace":"Tenders" }}
        eyebrow={tender.category}
        title={tender.title}
        intro={`Tender #${tender.id} · ${tender.category}`}
        actions={<span className={`dash-status status-${phase}`}>{phase==="waiting"?"Awaiting outcome":phase==="awarded"?"Contract in progress":phase}</span>}
      />

      <TenderOutcomePanel outcome={outcome} status={tender.status} tenderId={tenderId}/>
      {phase==="waiting"&&!outcome&&<p className="callout info" role="status">Detailed outcome status is temporarily unavailable. The final decision is not confirmed.</p>}
      {user&&published&&<ParticipationStatus key={`${viewer}:${tenderId}`} id={tenderId} role={user.role}/>}
      {user&&(tender.status==="awarded"||tender.status==="completed")&&(ownBuyer||assignedAuditor||isVendor||user.role==="admin")&&<ContractAward key={`${user.id}:${tender.id}`} tenderId={tender.id} role={user.role} userId={user.id}/>}
      {tender.integrity_policy&&Boolean(tender.qualification_requirements?.trim())&&user&&(user.role==="vendor"||user.role==="admin"||(user.role==="auditor"&&user.id===tender.assigned_auditor_id))&&tender.status!=="draft"&&<QualificationPanel key={`${user.id}:${tenderId}`} tenderId={tenderId} role={user.role} open={tender.status==="open"&&now<Date.parse(tender.bidding_end)-(onMidnight?(chain.midnight_cutoff_minutes??0)*60000:0)}/>}
      <nav className="detail-tabs" aria-label="Tender sections">{tabs.filter(t=>(t.id!=="tender-actions"||hasActions)&&(t.id!=="clarifications"||published)).map(t=><button key={t.id} type="button" aria-current={activeView===t.id?"page":undefined} onClick={()=>selectView(t.id)} className={activeView===t.id?"selected":""}><UiIcon name={t.icon}/>{t.label}</button>)}</nav>
      <div className="detail-content">
      {published&&<><BookmarkButton id={tenderId}/><Link className="dash-secondary" href={`/tenders/${tenderId}/report`}><UiIcon name="approvals"/> Procurement trust report ↗</Link></>}
      {chain.profile==="test"&&<div className="callout info">Simulated test tender. No real escrow or payment transactions.</div>}
      {activeView==="clarifications"&&published&&<Clarifications key={`${tenderId}:${user?.id}`} id={tenderId} open={canBid} ownBuyer={ownBuyer} focusId={focusQuestion}/>}
      {user&&<RoleHelp role={user.role} compact/>}
      <section hidden={activeView!=="overview"} className="detail-view">
        <PhaseBanner phase={phase} tender={tender} now={now} bidCount={bidSummary.indexed} revealedCount={revealedCount} cutoff={cutoff} online={webMidnight} action={nextAction} onAction={()=>selectView(nextView)}/>
      {tender.status === "cancelled" ? (
        <p className="muted">Procurement closed. The planned delivery milestones are not active contract obligations.</p>
      ) : (
        <ol className="stepper" data-phase={phase} aria-label="Tender progress">
          {STEPS.map((s, i) => (
            <li key={s} className={i < step ? "done" : i === step ? "now" : ""} aria-current={i === step ? "step" : undefined}>
              {s==="waiting"?"Verifying":s==="execution"?"Contract execution":s}
            </li>
          ))}
        </ol>
      )}




      <div className="facts detail-facts">
        <div><span className="eyebrow">Budget</span><b>{ada(tender.budget_lovelace)} ADA</b></div>
        <div><span className="eyebrow">Bidding closes</span><b>{when(tender.bidding_end)}</b></div>
        <div><span className="eyebrow">Reveal ends</span><b>{when(tender.reveal_end)}</b></div>
        {biddingClosed && tender.winning_bid != null && <div><span className="eyebrow">Winning bid</span><b>{ada(tender.winning_bid)} ADA</b></div>}
      </div>
        
        <div className="detail-overview-grid"><article className="dash-panel"><h2>About this tender</h2><p className="tender-description">{tender.description||"No description has been provided."}</p></article><article className="dash-panel"><h2>Supplier qualifications</h2><p className="tender-description">{tender.qualification_requirements||"No additional qualifications have been published."}</p></article><article className="dash-panel"><h2>At a glance</h2><div className="detail-counts"><div><b>{bidSummary.indexed}</b><span>Indexed bids</span></div><div><b>{milestones.length}</b><span>Milestones</span></div><div><b>{docs.length}</b><span>Documents</span></div></div><p className="muted">{tender.assigned_auditor_id!=null?`Independent auditor assigned · account #${tender.assigned_auditor_id}`:"An auditor will be assigned during eligible tender opening."}</p><Link className="dash-link" href="/guide">Understand the process <UiIcon name="arrow" size={16}/></Link></article></div>
      </section>
      <section hidden={activeView!=="tender-actions"} className="detail-view tender-actions-area"><div className="detail-section-head"><h2>What you can do</h2><p>Available actions depend on your account and the tender stage.</p></div>
      {!user&&<div className="callout info">Sign in to take part. <Link className="dash-link" href="/login">Sign in →</Link></div>}
      {user&&!ownBuyer&&!isVendor&&<div className="callout info">This account cannot publish or submit bids. {user.role==="auditor"?"Use Milestones to review eligible payments.":"Use the workspace to manage your authorized tasks."}</div>}
      {ownBuyer&&tender.status!=="draft"&&<p className="muted">Follow procurement progress in Overview, Bids and Milestones.</p>}
      {isVendor&&!canBid&&!canReveal&&<p className="muted">No bidding or reveal actions are available at this stage. {tender.status==="cancelled"?"This procurement has been closed.":awaitingWinner?"Wait for the recorded result; no additional reveals can be accepted.":"Review the current deadlines and your participation status."}</p>}
      {ownBuyer && tender.status === "draft" && <DraftEditor tender={tender} milestones={milestones} />}
      {ownBuyer && tender.status === "draft" && (
        <PublishForm tenderId={tenderId} creatorId={tender.creator_id} requireChainIds={!chain.placeholders_allowed} autoOpen={Boolean(chain.auto_open)} />
      )}
      {user?.role === "vendor" && onMidnight && !webMidnight && tender.midnight_contract && (canBid || canReveal) && (
        <MidnightBidPanel
          contract={tender.midnight_contract}
          phase={canBid ? "bidding" : "reveal"}
          closesAt={canBid ? tender.bidding_end : tender.reveal_end}
        />
      )}
      {ownBuyer && ["open", "reveal"].includes(tender.status) && (
        <CancelPanel tenderId={tenderId} status={tender.status} creatorId={tender.creator_id} />
      )}
      {isVendor && (!onMidnight || webMidnight) && canBid && (
        <BidForm key={`${user?.id}:${tenderId}`} tenderId={tenderId} requiresQualification={Boolean(tender.integrity_policy&&tender.qualification_requirements?.trim())} midnight={webMidnight} simulated={chain.profile==="test"} biddingEnd={tender.bidding_end} cutoffMinutes={cutoff} minimumBid={tender.minimum_bid_lovelace ?? 1} budget={tender.budget_lovelace} />
      )}
      {isVendor && (!onMidnight || webMidnight) && canReveal && (
        <RevealForm key={`${user?.id}:${tenderId}`} tenderId={tenderId} revealEnd={tender.reveal_end} midnight={webMidnight} cutoffMinutes={cutoff} />
      )}
      {(canReveal || awaitingWinner) && (
        <div className="stage-message" role="status"><UiIcon name="automation" size={24}/><p>
          Reveal progress: <b>{revealedCount}</b> of <b>{bidSummary.indexed}</b> sealed bids revealed.
          {awaitingWinner &&
            (revealedCount > 0
              ? " The reveal period has ended. Waiting for the recorded award…"
              : " The local index currently contains no revealed bids. Waiting for final outcome verification.")}
        </p></div>
      )}


      </section>
      <section hidden={activeView!=="chain-history"} className="detail-view">
      {(tender.escrow_tx || tender.midnight_contract) && (
        <section className="block">
          <h2>{hasRealReferences?"Recorded testnet references":"Recorded references (provenance not confirmed here)"}</h2>
          {tender.escrow_tx && (
            <p>
              {hasRealReferences?"Cardano escrow:":"Escrow reference:"}{" "}
              {!hasRealReferences?<code>{short(tender.escrow_tx)}</code>:<a className="dash-link" href={`https://preprod.cardanoscan.io/transaction/${tender.escrow_tx}`} target="_blank" rel="noreferrer">{short(tender.escrow_tx)}</a>}
            </p>
          )}
          {tender.midnight_contract && <p>{hasRealReferences?"Midnight contract:":"Contract reference:"} <code>{short(tender.midnight_contract)}</code></p>}
          {tender.winner_payout_key && <p>Winner payout key: <code>{short(tender.winner_payout_key)}</code></p>}
        </section>
      )}

      <section className="block">
        <h2>Transaction timeline</h2>
        <p className="muted sm">Recorded activity is refreshed automatically. Cardano transaction links allow independent testnet verification.</p>
        {events.length === 0 ? <p className="muted">No recorded events yet.</p> : <ol className="ct-timeline">{events.map(event => <li key={event.id}>
          <div><b>{event.event_type.replaceAll("_", " ")}{typeof event.payload?.reason==="string"&&reasonLabels[event.payload.reason]?` · ${reasonLabels[event.payload.reason]}`:""}</b><small>{event.chain} · {when(event.observed_at)}</small></div>
          {event.tx_hash && /^[0-9a-f]{64}$/i.test(event.tx_hash) && event.chain === "cardano" && hasRealReferences && <a className="dash-link" href={`https://preprod.cardanoscan.io/transaction/${event.tx_hash}`} target="_blank" rel="noreferrer">{short(event.tx_hash)} ↗</a>}
        </li>)}</ol>}
      </section>
      </section>
      <section hidden={activeView!=="milestones"} className="detail-view">      {tender.assigned_auditor_id != null && <p className="muted sm">Independent auditor assigned: account #{tender.assigned_auditor_id}</p>}
      {(ownBuyer||assignedAuditor)&&tender.status==="awarded"&&<div className="callout info"><strong>Review the supplier evidence before authorizing payment.</strong> <Link className="dash-secondary" href={`/contracts/${tender.id}`}>Open contract workspace →</Link></div>}
      <div className="detail-milestones"><MilestonesList
        tenderId={tenderId}
        initialMilestones={milestones}
        tenderStatus={tender.status}
        budgetLovelace={tender.winning_bid ?? tender.budget_lovelace}
        escrowVersion={tender.escrow_version ?? 1}
        creatorId={tender.creator_id}
        demoMode={chain.placeholders_allowed}
      /></div>

</section>
      <section hidden={activeView!=="bid-list"} className="block detail-view">
        <h2>Bids</h2>
        <p className="muted sm">Prices remain sealed until a valid reveal after bidding closes. The list reflects indexed submissions and may lag the blockchain.</p>
        {bidError?<p role="alert" className="err">{bidError}</p>:bidPage&&!bidRows?<p role="status">Loading bid records…</p>:listedBids.length === 0 ? (
          <p className="muted">{tender.status==="cancelled"?"No indexed bid records on this closed tender.":"No indexed bid records on this page yet."}</p>
        ) : (
          <ul className="list">
            {publicBids.map((b) => (
              <li key={b.bidder_key} className="bid-record">
                <div className="bid-record-key">
                  <span style={{ fontSize: "1.1rem" }}>{b.revealed_amount != null ? "🔓" : "🔒"}</span>
                  <div>
                    <code title={b.bidder_key}>{short(b.bidder_key)}</code>
                    <small className="muted sm" style={{ display: "block" }}>
                      Commitment: {short(b.commitment)}
                    </small>
                  </div>
                </div>
                <span className={`pill2 ${b.revealed_amount != null ? "approved" : ""}`}>
                  {b.revealed_amount != null ? `ADA ${ada(b.revealed_amount)}` : "SEALED"}
                </span>
              </li>
            ))}
          </ul>
        )}
        <div className="market-pagination"><button className="dash-secondary" disabled={!bidPage} onClick={()=>setBidPage(p=>p-1)}>Previous</button><span>Page {bidPage+1} / {Math.max(1,Math.ceil(bidSummary.indexed/50))}</span><button className="dash-secondary" disabled={(bidPage+1)*50>=bidSummary.indexed} onClick={()=>setBidPage(p=>p+1)}>Next</button></div>
      </section>

      <section hidden={activeView!=="documents"} className="block detail-view">
        <h2>Documents</h2>{downloadError&&<p className="err" role="alert">{downloadError}</p>}
        {docs.length === 0 ? (
          <p className="muted">No documents.</p>
        ) : (
          <ul className="list">
            {docs.map((d) => (
              <li key={d.id}>
                <button className="dash-link" onClick={()=>{setDownloadError("");downloadDocument(d.id,d.filename).catch(e=>setDownloadError(e.message));}}>{d.filename}</button>
                {ownBuyer&&tender.status==="draft"&&<button className="dash-secondary" type="button" onClick={async()=>{if(!window.confirm(`Remove ${d.filename} from this draft?`))return;setDownloadError("");try{await request(`/documents/${d.id}`,{method:"DELETE"});window.dispatchEvent(new Event("cleantender:refresh-tender"));}catch(e){setDownloadError(e instanceof Error?e.message:"Unable to remove document");}}}>Remove draft file</button>}
                <span className="muted sm">{kb(d.size_bytes)} · SHA-256 <code>{d.sha256.slice(0, 12)}…</code></span>
              </li>
            ))}
          </ul>
        )}
      </section>
      </div>
    </main>
    </>
  );
}
