"use client";
import {useState,useEffect,useRef} from "react";
import Link from "next/link";
import {usePathname} from "next/navigation";
import {motion,useReducedMotion} from "framer-motion";
import {useAuth} from "@/lib/authContext";
import UiIcon from "./UiIcon";
export default function UserNav(){
 const {user,logout}=useAuth();const [open,setOpen]=useState(false);const ref=useRef<HTMLDivElement>(null);const path=usePathname();const reduced=useReducedMotion();
 useEffect(()=>setOpen(false),[path,user?.id]);
 useEffect(()=>{const outside=(e:PointerEvent)=>{if(ref.current&&!ref.current.contains(e.target as Node))setOpen(false);};const key=(e:KeyboardEvent)=>{if(e.key==="Escape")setOpen(false);};document.addEventListener("pointerdown",outside);document.addEventListener("keydown",key);return()=>{document.removeEventListener("pointerdown",outside);document.removeEventListener("keydown",key);};},[]);
 if(!user)return null;const label=user.organization||user.full_name;
 return <div className="account-menu-wrap" ref={ref}><button className="account-trigger" type="button" aria-expanded={open} aria-label="Account menu" onClick={()=>setOpen(v=>!v)}><span className={`account-avatar role-${user.role}`}>{user.full_name.slice(0,1).toUpperCase()}</span><span className="account-name"><b>{label}</b><small>{user.role}</small></span><svg aria-hidden="true" viewBox="0 0 16 16" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="1.5"><path d="m4 6 4 4 4-4"/></svg></button>{open&&<motion.div className="account-dropdown" initial={reduced?false:{opacity:0,y:-4}} animate={{opacity:1,y:0}}><div className="account-summary"><span className="dash-kicker">SIGNED IN AS {user.role.toUpperCase()}</span><b>{user.full_name}</b><small>{user.email}</small></div><Link href={`/dashboard/${user.role}`} onClick={()=>setOpen(false)}><UiIcon name="overview"/>My workspace</Link>{user.role==="buyer"&&<Link href="/tenders?view=mine" onClick={()=>setOpen(false)}><UiIcon name="tenders"/>My tenders</Link>}<Link href="/account" onClick={()=>setOpen(false)}><UiIcon name="overview"/>My account</Link><Link href="/help" onClick={()=>setOpen(false)}><UiIcon name="actions"/>Help centre</Link><button className="signout-action" type="button" onClick={logout}>Sign out all sessions <UiIcon name="arrow" size={17}/></button></motion.div>}</div>;
}
