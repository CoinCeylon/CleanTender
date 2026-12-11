import Link from 'next/link';
import {contractJourney,milestoneStage} from '@/lib/contractJourney';
import type {ContractDetail} from '@/lib/contracts';
export default function ContractJourney({data,role,onNavigate}:{data:ContractDetail;role:string;onNavigate?:(hash:string)=>void}){
  const j=contractJourney(data,role);
  const internal=j.href.startsWith(`/contracts/${data.id}#`);
  return <section className="journey-panel" aria-label="Contract progress">
    <div className="journey-heading"><div><span className="dash-kicker">NEXT STEP · CONTRACT EXECUTION</span><h2>{j.title}</h2><p>{j.detail}</p></div>{internal&&onNavigate?<button type="button" className="btn" onClick={()=>onNavigate(j.href.split('#')[1])}>{j.label} →</button>:<Link className="btn" href={j.href}>{j.label} →</Link>}</div>
    <div className="journey-progress"><label>Milestones released <b>{j.released} / {j.total}</b></label><progress max={j.total||1} value={j.released}/></div>
    <ol className="journey-milestones">{[...data.milestones].sort((a,b)=>a.position-b.position).map(m=>{const stage=milestoneStage(m,data.escrow_version);const label={paid:'Released',audit:'Auditor review',payment:'Awaiting settlement',buyer:'Buyer review',delivery:'Delivery evidence',unknown:'Review state'}[stage];return <li key={m.position} data-stage={stage}><span>Milestone {m.position+1}</span><strong>{label}</strong></li>})}</ol>
    <p className="muted sm">Payment progress reflects recorded milestone states, not an independent live-chain verification.</p>
  </section>
}
