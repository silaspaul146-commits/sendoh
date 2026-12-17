import {notFound} from 'next/navigation';
import ContributionFlow from './contribution-flow';
import {Unavailable} from '../../unavailable';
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
