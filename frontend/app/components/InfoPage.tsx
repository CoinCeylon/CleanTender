import type {ReactNode} from 'react';
import Link from 'next/link';
import SiteHeader from './SiteHeader';
type Action={href:string;label:string};
export default function InfoPage({eyebrow,title,intro,children,primary={href:'/tenders',label:'Explore tenders'},secondary={href:'/help',label:'Get help'}}:{eyebrow:string;title:string;intro:string;children:ReactNode;primary?:Action;secondary?:Action}){return <><SiteHeader/><main className="info-page"><section className="info-hero"><div className="container"><span className="info-kicker">{eyebrow}</span><h1>{title}</h1><p>{intro}</p><div className="info-actions"><Link href={primary.href} className="btn">{primary.label} →</Link><Link href={secondary.href} className="info-outline">{secondary.label}</Link></div></div></section><div className="container info-body">{children}</div></main></>}
