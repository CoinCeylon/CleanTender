import Link from 'next/link';
import UiIcon from './UiIcon';
import {reasonLabels,reasonText,refundCopy,waitingCopy,type TenderOutcome} from '@/lib/tenderOutcome';

export default function TenderOutcomePanel({outcome,status,tenderId,report=false}:{outcome:TenderOutcome|null;status:string;tenderId:number;report?:boolean}){
 const cancelled=status==='cancelled';
 if(!cancelled&&!outcome?.waiting_state&&!['queued','running','failed'].includes(outcome?.refund_state||''))return null;
 if(!outcome)return <section className="dash-panel outcome-panel"><h2>Procurement cancelled</h2><p>Outcome evidence is temporarily unavailable. Refresh before drawing conclusions about the cause or refund.</p></section>;
 const reason=reasonLabels[outcome.reason]||reasonLabels.unknown;
 const waiting=waitingCopy[outcome.waiting_state||'']||refundCopy[outcome.refund_state]||waitingCopy.awaiting_verification;
 const refund=refundCopy[outcome.refund_state]||refundCopy.not_recorded;
 const showRefund=cancelled||['queued','running','failed'].includes(outcome.refund_state)||outcome.waiting_state==='no_winner';
 return <section className={`dash-panel outcome-panel ${cancelled?'outcome-closed':''}`} aria-label="Procurement outcome">
  <header className="outcome-heading"><div className="outcome-symbol"><UiIcon name={cancelled?'close':'automation'} size={26}/></div><div><span className="dash-kicker">{cancelled?'FINAL PROCUREMENT OUTCOME':'PROCESSING STATUS'}</span><h2>{cancelled?reason:waiting[0]}</h2><p>{cancelled?(reasonText[outcome.reason]||reasonText.unknown):waiting[1]}</p></div></header>
  {cancelled&&<div className="outcome-facts"><div><small>Indexed commitments</small><strong>{outcome.indexed_commitments}</strong></div><div><small>Indexed reveals</small><strong>{outcome.indexed_reveals??'Not public yet'}</strong></div><div><small>Contract award</small><strong>Not awarded</strong></div></div>}
  {cancelled&&<p className="muted sm">{outcome.reason_evidence==='historical'?'Reason inferred from historical recorded outcome evidence. ':outcome.reason_evidence==='recorded'?'Reason recorded by the application. ':''}{outcome.source?`Decision source: ${outcome.source}. `:''}Indexed counts may lag the blockchain. {outcome.cancelled_at?`Recorded ${new Date(outcome.cancelled_at).toLocaleString()}.`:''}</p>}
  {showRefund&&<div className="outcome-finance"><UiIcon name="wallet" size={24}/><div><span className="dash-kicker">FINANCIAL OUTCOME</span><h3>{refund[0]}</h3><p>{refund[1]}</p>{outcome.refund_transaction&&<a className="dash-link" href={`https://preprod.cardanoscan.io/transaction/${outcome.refund_transaction}`} target="_blank" rel="noreferrer">Inspect Cardano refund ↗</a>}</div></div>}
  {!report&&<Link className="dash-secondary" href={`/tenders/${tenderId}#chain-history`}>Review recorded activity <UiIcon name="arrow" size={16}/></Link>}
 </section>;
}
