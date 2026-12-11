import type { ContractDetail } from './contracts';
export type JourneyMilestone = ContractDetail['milestones'][number];
export function milestoneStage(m: JourneyMilestone, escrowVersion: number) {
  if (m.status === 'released') return 'paid';
  if (m.status === 'approved') return escrowVersion === 2 && !m.audit_approved ? 'audit' : 'payment';
  if (m.status === 'pending') return m.deliveries[0]?.status === 'submitted' ? 'buyer' : 'delivery';
  return 'unknown';
}
export function contractJourney(c: ContractDetail, role: string) {
  const rows = [...c.milestones].sort((a,b)=>a.position-b.position);
  const released = rows.filter(m=>m.status==='released').length;
  const next = rows.find(m=>m.status!=='released');
  const base = `/contracts/${c.id}`;
  const result = (title:string, detail:string, href:string, label:string) => ({title,detail,href,label,released,total:rows.length,position:next?.position});
  if(c.status==='completed') return result('Contract completed','Review recorded payments and the public evidence report.',`/tenders/${c.id}/report`,'View trust report');
  if(c.payment_held) return result('Payments suspended','A formal dispute is open. New application-initiated payments are paused; already submitted transactions cannot be reversed.',`${base}#issues`,'Review disputes');
  if(c.supplier===null) return result('Supplier association unresolved','The award is recorded but the operator must verify the winning account before supplier delivery can proceed.',`${base}#overview`,'Inspect award');
  if(!next) return result(rows.length?'Awaiting final reconciliation':'Milestone plan unavailable',rows.length?'All milestones are marked released; completion has not yet been recorded.':'Ask the operator to inspect the contract plan.',`${base}#payments`,'Review payments');
  const n=`Milestone ${next.position+1}`;
  const href=`${base}#milestone-${next.position}`;
  switch(milestoneStage(next,c.escrow_version)) {
    case 'delivery': return result(c.can_submit?'Submit delivery evidence':'Waiting for supplier delivery',`${n}: ${next.deliveries[0]?.status==='returned'?'corrections requested.':'delivery evidence is required.'}`,href,c.can_submit?'Submit deliverable':'View deliverables');
    case 'buyer': return result(c.can_review?'Review supplier evidence':'Waiting for buyer review',`${n}: the supplier has submitted evidence.`,href,c.can_review?'Review delivery':'View evidence');
    case 'audit': return result(c.can_audit&&role==='auditor'?'Review and authorize payment':'Waiting for independent auditor',`${n}: buyer approval recorded.`,href,c.can_audit&&role==='auditor'?'Review authorization':'View evidence');
    case 'payment': return result('Payment awaiting settlement',`${n}: required approval state recorded. Check payment processing and confirmation.`,`${base}#payments`,'View payment status');
    default: return result('Review milestone state',`${n}: status not recognized.`,href,'Inspect milestone');
  }
}
