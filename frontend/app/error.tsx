"use client";
import Shell from "../components/Shell";
export default function ErrorPage({ reset }: { reset: () => void }) { return <Shell><h1>Something went wrong</h1><p className="subtitle">We couldn’t load this page. Please try again.</p><button className="primary" onClick={reset}>Try again</button></Shell>; }
