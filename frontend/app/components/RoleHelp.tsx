import Link from 'next/link';
import UiIcon from './UiIcon';
import {guides,type GuideRole} from '@/lib/userGuides';
/** Contextual, optional guidance; never blocks a workflow or implies completion. */
export default function RoleHelp({role,compact=false}:{role:GuideRole;compact?:boolean}){const guide=guides[role];return <aside className={`role-help ${compact?'compact':''}`} aria-label={`${guide.title} instructions`}><span className={`guide-role-icon tone-${guide.color}`}><UiIcon name={guide.icon} size={24}/></span><div><strong>{compact?'Need help with this task?':`New to the ${guide.title.toLowerCase()} workspace?`}</strong><p>{compact?'Check the instructions, prerequisites and recovery advice.':guide.intro}</p></div><Link className="dash-secondary" href={`/guide/${role}`}>Read {guide.title.toLowerCase()} guide <UiIcon name="arrow" size={17}/></Link></aside>}
