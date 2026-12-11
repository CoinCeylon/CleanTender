import Link from 'next/link';
import {home} from '@/content/site';
export default function HomeStart(){return <section className="ed-wrap ed-role-band">{home.roles.map(r=><Link key={r.role} className="ed-role" href={r.href}><div><h2>{r.title}</h2><p>{r.text}</p></div></Link>)}</section>}
