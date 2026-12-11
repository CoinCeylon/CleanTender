import Link from 'next/link';
import {home} from '@/content/site';
export default function HomeTrust(){return <section className="ed-wrap ed-section"><h2>{home.manifesto.title}</h2><p>{home.limits}</p><Link href="/transparency" className="ed-inline">View public records →</Link></section>}
