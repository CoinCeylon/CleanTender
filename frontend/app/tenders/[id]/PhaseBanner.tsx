"use client";
import {motion,useReducedMotion} from "framer-motion";
import UiIcon from "../../components/UiIcon";
import type {Tender} from "@/lib/api";

import type {Phase} from "@/lib/tenderPresentation";
const copy: Record<Phase,{label:string;title:string;text:string;icon:string}> = {
  draft:{label:"Draft",title:"Ready when you are",text:"Review the requirements and payment schedule before opening this tender.",icon:"tenders"},
  open:{label:"Bidding open",title:"A fair chance for every supplier",text:"Suppliers can submit a private price. Only sealed commitments are visible during bidding.",icon:"lock"},
  reveal:{label:"Reveal period",title:"Time to reveal sealed bids",text:"Suppliers must reveal their own bid with the original receipt. Unrevealed bids cannot win.",icon:"receipts"},
  waiting:{label:"Awaiting outcome",title:"Checking the final bids",text:"The worker must verify the final result and record the award or eligible refund. This can take a few minutes.",icon:"automation"},
  awarded:{label:"Awarded",title:"A winning bid has been recorded",text:"Work can now proceed. Payments depend on the required milestone approvals.",icon:"approvals"},
  completed:{label:"Completed",title:"Procurement completed",text:"The required milestone payments have been recorded. Review the transaction history for details.",icon:"approvals"},
  cancelled:{label:"Cancelled",title:"This tender is closed",text:"No further bids are accepted. Check the activity history for any recorded refund.",icon:"tenders"},
};
function timeLeft(end:string,now:number){const seconds=Math.max(0,Math.ceil((Date.parse(end)-now)/1000));if(!Number.isFinite(seconds))return "Unavailable";const d=Math.floor(seconds/86400),h=Math.floor(seconds/3600)%24,m=Math.floor(seconds/60)%60,s=seconds%60;return `${d?`${d}d `:""}${String(h).padStart(2,"0")}h ${String(m).padStart(2,"0")}m ${String(s).padStart(2,"0")}s`;}
export default function PhaseBanner({phase,tender,now,bidCount,revealedCount,cutoff,online,action,onAction}:{phase:Phase;tender:Tender;now:number;bidCount:number;revealedCount:number;cutoff:number;online:boolean;action:string;onAction:()=>void}){
  const reduced=useReducedMotion();const c=copy[phase];const awarded=phase==="awarded"||phase==="completed";const timed=phase==="open"||phase==="reveal";const deadline=phase==="open"?tender.bidding_end:tender.reveal_end;const close=Date.parse(deadline)-(online?cutoff*60000:0);const remaining=timed&&now>=close;
  const money=(n:number)=> (n/1e6).toLocaleString(undefined,{maximumFractionDigits:6});
  return <motion.section key={phase} initial={reduced?false:{opacity:0,y:8}} animate={{opacity:1,y:0}} transition={{duration:.25}} className={`phase-banner phase-${phase}`}>
    <div className="phase-main"><div className="phase-kicker"><span className="phase-dot"/>{c.label}</div><h2>{c.title}</h2><p>{c.text}</p><button className="phase-action" onClick={onAction}>{action}<UiIcon name="arrow" size={18}/></button></div>
    <div className="phase-visual">
      <motion.div className="phase-orbit" initial={reduced||!awarded?false:{scale:.8,opacity:.4}} animate={{scale:1,opacity:1}} transition={{type:"spring",stiffness:220,damping:20}}><div className={`phase-icon ${phase==="waiting"?"waiting-pulse":""}`}><UiIcon name={c.icon} size={40}/></div>{awarded&&<span className="phase-sparkles" aria-hidden="true">✦<i>✧</i><b>✦</b></span>}</motion.div>
      {timed?<><small>{remaining?(online?"Online submissions closed":"Deadline passed"):"Time left until deadline"}</small><strong className="phase-clock" aria-label={remaining?"Submission cutoff passed":"Time remaining"}>{timeLeft(deadline,now)}</strong>{online&&<small>Online cutoff: {cutoff} min before deadline</small>}</>:awarded&&tender.winning_bid!=null?<><small>Recorded winning bid</small><strong>{money(tender.winning_bid)} ADA</strong></>:phase==="waiting"?<><small>Recorded reveals</small><strong>{revealedCount} / {bidCount}</strong><span className="phase-progress"><i style={{width:`${bidCount?Math.min(100,revealedCount/bidCount*100):0}%`}}/></span></>:<><small>Allocated budget</small><strong>{money(tender.budget_lovelace)} ADA</strong></>}
      <small>Testnet · no real currency</small>
    </div>
  </motion.section>;
}
