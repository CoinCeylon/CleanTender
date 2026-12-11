"use client";
import { refreshTender } from "@/lib/api";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/lib/authContext";
import { canManageTender } from "@/lib/permissions";
import { updateTender, uploadTenderDocument, type Tender, type Milestone } from "@/lib/api";

const localDate = (value: string) => {const d=new Date(value);return new Date(d.getTime()-d.getTimezoneOffset()*60000).toISOString().slice(0,16);};
function lovelace(value: string): number { if(!/^\d+(\.\d{1,6})?$/.test(value.trim())) throw new Error("Use ADA amounts with at most six decimal places."); const [a,b=""]=value.trim().split(".");const n=Number(a)*1_000_000+Number(b.padEnd(6,"0"));if(!Number.isSafeInteger(n)||n<1_000_000) throw new Error("Each milestone must be at least 1 ADA.");return n; }

export default function DraftEditor({tender,milestones}:{tender:Tender;milestones:Milestone[]}) {
  const {user}=useAuth(); const router=useRouter();
  const [title,setTitle]=useState(tender.title),[description,setDescription]=useState(tender.description),[category,setCategory]=useState(tender.category);
  const [qualifications,setQualifications]=useState(tender.qualification_requirements??"");
  const [bidding,setBidding]=useState(localDate(tender.bidding_end)),[reveal,setReveal]=useState(localDate(tender.reveal_end));
  const [plan,setPlan]=useState(milestones.map(m=>String(m.amount_lovelace/1e6)));
  const [expanded,setExpanded]=useState(false),[file,setFile]=useState<File|null>(null),[message,setMessage]=useState(""),[busy,setBusy]=useState(false);
  if(!canManageTender(user,tender.creator_id)) return null;
  async function save(e:React.FormEvent){e.preventDefault();setBusy(true);setMessage("");try{const amounts=plan.map(lovelace);const budget=amounts.reduce((s,n)=>s+n,0);if(!Number.isSafeInteger(budget))throw new Error("Budget is too large.");await updateTender(tender.id,{title,description,category,qualification_requirements:qualifications,bidding_end:new Date(bidding).toISOString(),reveal_end:new Date(reveal).toISOString(),budget_lovelace:budget,milestones:amounts.map(amount_lovelace=>({amount_lovelace}))});setMessage("Draft updated.");refreshTender();}catch(err){setMessage(err instanceof Error?err.message:"Draft update failed.");}finally{setBusy(false);}}
  async function upload(){if(!file)return;setBusy(true);setMessage("");try{await uploadTenderDocument(tender.id,file);setFile(null);setMessage("Document uploaded and SHA-256 recorded.");refreshTender();}catch(err){setMessage(err instanceof Error?err.message:"Upload failed.");}finally{setBusy(false);}}
  return <section className="panel"><button type="button" className="btn btn-sm" onClick={()=>setExpanded(!expanded)}>{expanded?"Close draft editor":"Edit draft / attach documents"}</button>
    {expanded&&<><p className="muted sm">Edit terms and attach specifications before opening. Once escrow opening starts, terms and documents are frozen.</p><form className="form" onSubmit={save}>
      <label className="field">Title<input value={title} onChange={e=>setTitle(e.target.value)} required minLength={3} maxLength={200}/></label>
      <label className="field">Description<textarea value={description} onChange={e=>setDescription(e.target.value)}/></label>
      <label className="field">Supplier qualifications<textarea maxLength={12000} value={qualifications} onChange={e=>setQualifications(e.target.value)}/></label>
      <label className="field">Category<input value={category} onChange={e=>setCategory(e.target.value)} required/></label>
      <label className="field">Bidding ends<input type="datetime-local" value={bidding} onChange={e=>setBidding(e.target.value)} required/></label>
      <label className="field">Reveal ends<input type="datetime-local" value={reveal} onChange={e=>setReveal(e.target.value)} required/></label>
      {plan.map((amount,i)=><label className="field" key={i}>Milestone {i+1} (ADA)<input inputMode="decimal" value={amount} onChange={e=>setPlan(p=>p.map((a,j)=>i===j?e.target.value:a))}/>{plan.length>1&&<button type="button" onClick={()=>setPlan(p=>p.filter((_,j)=>j!==i))}>Remove milestone</button>}</label>)}
      <button type="button" className="btn btn-sm" onClick={()=>setPlan(p=>[...p,""])}>Add milestone</button><button type="submit" className="btn" disabled={busy}>Save draft</button>
    </form><label className="field">Tender document (PDF, PNG, JPG or DOCX)<input type="file" accept=".pdf,.png,.jpg,.jpeg,.docx" onChange={e=>setFile(e.target.files?.[0]??null)}/></label><button type="button" className="btn btn-sm" disabled={!file||busy} onClick={upload}>Upload document</button></>}
    {message&&<p role="status">{message}</p>}
  </section>;
}
