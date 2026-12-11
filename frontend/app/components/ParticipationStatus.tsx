'use client';
import {useEffect,useState} from 'react';
import Link from 'next/link';
import {participationFor,type Participation} from '@/lib/participation';
import {request} from '@/lib/api';
import {reasonLabels} from '@/lib/tenderOutcome';
import {loadReceipt} from '../tenders/[id]/bidReceipt';
export default function ParticipationStatus({id,role}:{id:number;role:string}){
 const [record,setRecord]=useState<Participation|null>(null),[error,setError]=useState('');
 useEffect(()=>{if(role!=='vendor')return;let live=true;request(`/my/tender-visits/${id}`,{method:'PUT'}).catch(()=>{if(live)setError('Viewing history could not be saved.')});return()=>{live=false}},[id,role]);
 useEffect(()=>{if(role!=='vendor')return;let live=true,running=false;async function load(){if(running)return;running=true;try{const r=await participationFor(id);if(live){setRecord(r);setError('')}}catch{if(live)setError('Your participation status is temporarily unavailable.')}finally{running=false}}void load();const timer=setInterval(load,10000);window.addEventListener('cleantender:refresh-tender',load);window.addEventListener('focus',load);return()=>{live=false;clearInterval(timer);window.removeEventListener('cleantender:refresh-tender',load);window.removeEventListener('focus',load)}},[id,role]);
 if(role!=='vendor')return error?<p className="muted" role="status">{error}</p>:null;
 return <aside className="participation-status"><div><span className="dash-kicker">YOUR PARTICIPATION</span><h3>{record?.won?'You won this tender':record?.bid_states.length?record.bid_states.join(' · '):record?'No account-linked bid recorded':'Checking your participation…'}</h3>{record?.phase==='cancelled'&&<p>{reasonLabels[record.outcome?.reason||'unknown']||reasonLabels.unknown}. No further bidding action is required.</p>}{error&&<p role="status">{error}</p>}{record?.bid_states.some(s=>s==='reveal required'||s==='reveal failed')&&!loadReceipt(id)&&<p>Restore your original bid receipt to reveal on this device.</p>}</div><Link className="dash-secondary" href={record?.won?`/contracts/${id}`:'/dashboard/vendor#participation'}>{record?.won?'Open contract':'My tenders'} →</Link></aside>
}
