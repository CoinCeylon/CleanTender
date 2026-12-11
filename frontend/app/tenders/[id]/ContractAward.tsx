'use client';
import {useEffect,useState} from 'react';
import Link from 'next/link';
import {ApiError,request} from '@/lib/api';
import {money,type ContractDetail} from '@/lib/contracts';
import ContractJourney from '../../components/ContractJourney';
export default function ContractAward({tenderId,role,userId}:{tenderId:number;role:string;userId:number}){
 const [data,setData]=useState<ContractDetail|null>(null),[status,setStatus]=useState('loading'),[rev,setRev]=useState(0);
 useEffect(()=>{let alive=true,running=false;setData(null);setStatus('loading');async function load(){if(running)return;running=true;try{const d=await request<ContractDetail>(`/contracts/${tenderId}`);if(alive){setData(d);setStatus('ready')}}catch(e){if(alive){setData(null);setStatus(e instanceof ApiError&&e.status===403?'restricted':'error')}}finally{running=false}}void load();const timer=setInterval(load,15000);window.addEventListener('focus',load);return()=>{alive=false;clearInterval(timer);window.removeEventListener('focus',load)}},[tenderId,userId,role,rev]);
 if(status==='restricted')return <aside className="journey-panel"><h3>Contract access is restricted</h3><p>Only the authorized buyer, winning supplier, assigned auditor and administrators may access the private contract. If you expected access, check your account-linked award with the operator.</p><Link className="dash-secondary" href={`/dashboard/${role}#${role==='vendor'?'participation':'contracts'}`}>Return to workspace →</Link></aside>;
 if(!data)return <aside className="journey-panel" role="status">{status==='error'?<>Contract status could not be loaded. <button className="dash-secondary" onClick={()=>setRev(v=>v+1)}>Retry read</button></>: 'Checking your contract access…'}</aside>;
 return <><article className="award-glass"><div><span className="dash-kicker">{data.status==='completed'?'CONTRACT COMPLETED':'AWARD RECORDED'}</span><h2>{role==='vendor'?'You won this tender':data.supplier?.organization||data.supplier?.name||'Winning supplier identity unresolved'}</h2><p>{data.supplier?'Winning supplier linked to the recorded award.':'This award has no verified account association. Operator review required.'} · {money(data.winning_bid)}</p></div><Link className="btn" href={`/contracts/${tenderId}`}>Open contract →</Link></article><ContractJourney data={data} role={role}/></>;
}
