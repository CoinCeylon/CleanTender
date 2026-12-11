import PageHeader from '../components/PageHeader';
import SiteHeader from '../components/SiteHeader';
import TenderBrowser from './TenderBrowser';
export default async function TendersPage({searchParams}:{searchParams:Promise<{view?:string}>}){const {view}=await searchParams;return <><SiteHeader/><main className="container page"><PageHeader eyebrow="PROCUREMENT MARKETPLACE" title="Explore opportunities." intro="Search published procurement records, follow the current phase and find work that matches your business."/><TenderBrowser initialView={view==='mine'?'mine':'all'}/></main></>}
