"use client";
import {useState} from "react";
import Link from "next/link";
import {motion,useReducedMotion} from "framer-motion";
import UiIcon from "./UiIcon";
import type {UserRole} from "@/lib/authContext";

import {sections} from "@/content/workspaces";
export {sections} from "@/content/workspaces";
export default function WorkspaceNav({role,active,onSelect,taskCount}:{role:UserRole;active:string;onSelect:(id:string)=>void;taskCount:number}) {
 const reduce=useReducedMotion();
 const [search,setSearch]=useState("");
 return <nav className="workspace-menu" aria-label="Workspace navigation">
   <input className="apex-nav-search" aria-label="Find workspace section" placeholder="Find a section" value={search} onChange={e=>setSearch(e.target.value)}/>
   {sections[role].filter(([,label])=>label.toLowerCase().includes(search.toLowerCase())).map(([id,label])=><button type="button" key={id} aria-current={active===id?"page":undefined} className={active===id?"selected":""} onClick={()=>onSelect(id)}>
     {active===id&&<motion.span className="workspace-nav-indicator" layoutId="workspace-selection" transition={reduce?{duration:0}:{type:"spring",stiffness:400,damping:36}}/>}
     <UiIcon name={id}/><span className="workspace-menu-label">{label}</span>{id==="actions"&&taskCount>0&&<span className="workspace-count">{taskCount}</span>}
   </button>)}
   <div className="workspace-nav-divider"/><Link href="/tenders"><UiIcon name="external"/>Browse marketplace</Link>
   {role==="buyer"&&<Link href="/tenders/new" className="workspace-create"><UiIcon name="plus"/>Create tender</Link>}
   <Link href="/saved"><UiIcon name="bookmark"/>Saved opportunities</Link>
   <Link href="/transparency"><UiIcon name="approvals"/>Transparency</Link>
   <Link href={`/guide/${role}`}><UiIcon name="receipts"/>My user guide</Link>
 </nav>;
}
