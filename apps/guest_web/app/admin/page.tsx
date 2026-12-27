import type {Metadata} from 'next';
import Dashboard from './dashboard';
import './admin.css';

export const dynamic = 'force-dynamic';
export const metadata: Metadata = {title: 'Dashboard · Sendoh', robots: {index: false, follow: false}};
export default function Page() { return <Dashboard/>; }
