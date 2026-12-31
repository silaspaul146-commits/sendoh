import {notFound} from 'next/navigation';
import ContributionFlow from './contribution-flow';
import {Unavailable} from '../../unavailable';
import type {Metadata} from 'next';
import {getLang} from '../../server-lang';
import {translate} from '../../i18n';
import {snapshot,progressLines} from './summary';
export const dynamic='force-dynamic';
export const maxDuration=60;
/** The server may be asleep after a quiet spell: keep asking for up to 50 seconds while the loading screen shows. */
async function load(url:string){
 const until=Date.now()+50000;
 for(;;){
  try{
   const response=await fetch(url,{cache:'no-store',signal:AbortSignal.timeout(Math.max(1000,until-Date.now()))});
   if(![502,503,504].includes(response.status)||Date.now()>until-4000)return response;
  }catch(error){if(Date.now()>until-4000)throw error;}
  await new Promise(resolve=>setTimeout(resolve,2000));
 }
}
/** The WhatsApp preview: progress as it is when the link is shared. The image address changes with progress, so no app shows an old picture. */
export async function generateMetadata({params}:{params:Promise<{token:string}>}):Promise<Metadata>{
 const {token}=await params;
 const [c,lang]=await Promise.all([snapshot(token),getLang()]);
 if(!c)return {};
 const p=progressLines(lang,c);
 const title=[c.name,p.round,p.who??p.amount].filter(Boolean).join(' · ');
 const description=[p.who?p.amount:null,translate(lang,'Organized by {organizer}',{organizer:c.organizer_name}),
  p.closed?translate(lang,'Closed · no new contributions'):translate(lang,'Pay with Mobile Money. No app needed.')].filter(Boolean).join(' · ');
 const image=`/c/${encodeURIComponent(token)}/preview?v=${p.paid}-${p.members}-${p.raised}-${c.status}`;
 return {title:c.name,description,
  openGraph:{type:'website',url:`/c/${encodeURIComponent(token)}`,siteName:'Sendoh',title,description,images:[{url:image,width:1200,height:630,alt:title}]},
  twitter:{card:'summary_large_image',title,description,images:[image]}};
}
export default async function Collection({params}:{params:Promise<{token:string}>}) {
 const {token}=await params;
 const base=process.env.API_INTERNAL_URL??'http://127.0.0.1:8000';
 let response:Response;
 try {response=await load(`${base}/api/v1/public/collections/${encodeURIComponent(token)}`);}
 catch {return <Unavailable/>}
 if(response.status===404) notFound();
 if(!response.ok) return <Unavailable/>;
 return <ContributionFlow collection={await response.json()} token={token}/>;
}
