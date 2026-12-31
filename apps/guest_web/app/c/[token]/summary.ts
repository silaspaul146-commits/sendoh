import type {Lang} from '../../i18n';
import {translate,formatMoney} from '../../i18n';

/** What the shared link says about progress. Counts and totals only: a link can be forwarded beyond the group, so never names. */
export type Snapshot={name:string;organizer_name:string;status:string;target_amount:number|null;round?:number;recurring?:boolean;
 totals?:{confirmed_amount:number;cash_amount:number|null;members?:number;members_paid?:number}};

/** Quick read for link previews: a preview that waits for a sleeping server never shows, so give up after a few seconds. */
export async function snapshot(token:string):Promise<Snapshot|null>{
 const base=process.env.API_INTERNAL_URL??'http://127.0.0.1:8000';
 try{
  const r=await fetch(`${base}/api/v1/public/collections/${encodeURIComponent(token)}`,{cache:'no-store',signal:AbortSignal.timeout(6000)});
  return r.ok?await r.json():null;
 }catch{return null;}
}

export function progressLines(lang:Lang,c:Snapshot){
 const t=(s:string,v?:Record<string,string|number>)=>translate(lang,s,v),money=(n:number)=>formatMoney(lang,n);
 const raised=(c.totals?.confirmed_amount??0)+(c.totals?.cash_amount??0);
 const members=c.totals?.members??0,paid=c.totals?.members_paid??0;
 const who=members>0?t('{paid} of {members} paid',{paid,members}):null;
 const amount=c.target_amount?t('{raised} of {target}',{raised:money(raised),target:money(c.target_amount)}):t('{raised} raised',{raised:money(raised)});
 const closed=c.status==='CLOSED'||c.status==='SETTLED';
 const round=c.recurring?t('Round {round}',{round:c.round??1}):null;
 return {who,amount,raised,members,paid,closed,round,
  // Fill: by money when there is a target, else by people.
  fill:c.target_amount?Math.min(1,raised/c.target_amount):members?paid/members:0};
}
