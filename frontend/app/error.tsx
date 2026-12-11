"use client";
import Link from "next/link";
export default function ErrorPage({reset}:{error:Error & {digest?:string};reset:()=>void}) {
  return <main className="container page page-narrow"><h1>Something went wrong</h1><p>We could not render this page. Retry, or return to the workspace. If you were submitting a transaction, check its status before retrying.</p><button className="btn" onClick={reset}>Retry page</button> <Link className="link" href="/">Return home</Link></main>;
}
