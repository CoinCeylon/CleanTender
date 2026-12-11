"use client";
import {useEffect,useRef,useState} from "react";
import Link from "next/link";
import {usePathname} from "next/navigation";
import {motion,useReducedMotion} from "framer-motion";
import {useAuth} from "@/lib/authContext";
import AccountControls from "./AccountControls";
import WalletModal from "./WalletModal";
import UiIcon from "./UiIcon";

import {brand,navigation as publicLinks} from "@/content/site";
import NotificationBell from "./NotificationBell";
import ThemeControl from "./ThemeControl";
import {API_URL} from "@/lib/api";
/** A single adaptive navigation system. The brand always leads home. */
export default function SiteHeader(_props:{links?:[string,string][];stuck?:boolean}) {
 const {user}=useAuth();const path=usePathname()??"/";const reduced=useReducedMotion();
 const [open,setOpen]=useState(false);const ref=useRef<HTMLElement>(null);
 useEffect(()=>setOpen(false),[path,user?.id]);
 useEffect(()=>{const close=(e:KeyboardEvent)=>{if(e.key==="Escape")setOpen(false);};const outside=(e:PointerEvent)=>{if(ref.current&&!ref.current.contains(e.target as Node))setOpen(false);};document.addEventListener("keydown",close);document.addEventListener("pointerdown",outside);return()=>{document.removeEventListener("keydown",close);document.removeEventListener("pointerdown",outside);};},[]);
 const [profile,setProfile]=useState("");
 useEffect(()=>{let live=true;fetch(`${API_URL}/config/chain`,{cache:"no-store",signal:AbortSignal.timeout(10000)}).then(r=>r.ok?r.json():null).then(v=>{if(live&&v)setProfile(v.profile??"");}).catch(()=>{});return()=>{live=false;};},[]);
 const links=user?[["Workspace",`/dashboard/${user.role}`],...publicLinks]:[...publicLinks,["Join as vendor","/register"]];
 const active=(href:string)=>path===href||path.startsWith(`${href}/`);
 const skipToMain=(e:React.MouseEvent<HTMLAnchorElement>)=>{const main=document.querySelector<HTMLElement>("main");if(!main)return;e.preventDefault();main.tabIndex=-1;main.focus({preventScroll:true});main.scrollIntoView({block:"start",behavior:"instant"});};
 return <><a href="#main-content" onClick={skipToMain} className="ct-skip-link">Skip to main content</a><header className={`product-nav ${path==="/"?"editorial-nav":""}`} ref={ref}><nav className="product-nav-inner" aria-label="Main navigation"><Link href="/" className="logo" aria-label="CleanTender home"><span className="logo-mark" aria-hidden="true"/><span className="brand-wordmark">{brand.name}<small>BY {brand.company.toUpperCase()}</small></span></Link><div className="product-nav-links" id="desktop-nav">{links.filter(([,href])=>href!=="/register").map(([label,href])=><Link key={href} href={href} aria-current={active(href)?"page":undefined} className={active(href)?"selected":""}>{label}{active(href)&&<motion.span layoutId="main-nav-active" className="nav-active-marker" transition={reduced?{duration:0}:{type:"spring",stiffness:440,damping:38}}/>}</Link>)}</div><div className="product-nav-actions"><ThemeControl/><NotificationBell/><AccountControls/><button type="button" className="icon-button mobile-nav-button" aria-label={open?"Close navigation":"Open navigation"} aria-controls="mobile-nav" aria-expanded={open} onClick={()=>setOpen(v=>!v)}><UiIcon name={open?"close":"menu"}/></button></div></nav>{open&&<motion.nav id="mobile-nav" className="mobile-nav-panel" aria-label="Mobile navigation" initial={reduced?false:{opacity:0,y:-6}} animate={{opacity:1,y:0}}>{(user?links:[...links,["Sign in","/login"]]).map(([label,href])=><Link key={href} href={href} aria-current={active(href)?"page":undefined} onClick={()=>setOpen(false)}>{label}<UiIcon name="arrow" size={18}/></Link>)}</motion.nav>}</header>{["demo","test","production"].includes(profile)&&<div className="environment-strip">{profile==="test"?"TEST · Simulated procurement · No blockchain transactions":profile==="demo"?"DEMO · Cardano testnet · Shared demo accounts enabled":"PRODUCTION PROFILE · Testnet only · Individual accounts"}</div>}<WalletModal/></>;
}
