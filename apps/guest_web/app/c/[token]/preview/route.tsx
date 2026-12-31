import {ImageResponse} from 'next/og';
import {readFile} from 'node:fs/promises';
import path from 'node:path';
import {getLang} from '../../../server-lang';
import {translate} from '../../../i18n';
import {snapshot,progressLines} from '../summary';

export const runtime='nodejs';
export const dynamic='force-dynamic';

/** The card WhatsApp shows for a collection link: how far the group is, at the moment it was shared. */
export async function GET(_:Request,{params}:{params:Promise<{token:string}>}){
 const {token}=await params;
 const file=(...parts:string[])=>readFile(path.join(process.cwd(),...parts));
 const [c,lang,mark,display,body,bodyBold]=await Promise.all([snapshot(token),getLang(),file('public','sendoh-mark.svg'),
  file('app','fonts','card','bricolage-700.ttf'),file('app','fonts','card','figtree-500.ttf'),file('app','fonts','card','figtree-700.ttf')]);
 if(!c)return Response.redirect(new URL('/opengraph-image',process.env.NEXT_PUBLIC_SITE_URL??'https://sendoh.vercel.app'),302);
 const t=(s:string,v?:Record<string,string|number>)=>translate(lang,s,v);
 const p=progressLines(lang,c);
 // The card fonts carry no narrow spaces (French money): use plain ones.
 const plain=(s:string|null)=>(s??'').replace(/[\u202f\u00a0]/g,' ');
 const name=c.name.length>34?c.name.slice(0,33)+'…':c.name;
 const by=[t('Organized by {organizer}',{organizer:c.organizer_name}),p.round,p.closed?t('Closed'):null].filter(Boolean).join(' · ');
 const headline=p.who??p.amount;
 const D='Bricolage',B='Figtree';
 return new ImageResponse(
  // Brand: ivory page, the deep teal card from Home, orange progress. Same shapes as the app.
  <div style={{display:'flex',flexDirection:'column',width:'100%',height:'100%',padding:'48px 56px 44px',background:'#FBF9F6',color:'#0D3232',fontFamily:B}}>
   <div style={{display:'flex',alignItems:'center',gap:14}}>
    {/* eslint-disable-next-line @next/next/no-img-element */}
    <img src={`data:image/svg+xml;base64,${mark.toString('base64')}`} alt="" width={30} height={45}/>
    <span style={{fontFamily:D,fontSize:36,color:'#008080',letterSpacing:0.5}}>SENDOH</span>
   </div>
   <div style={{display:'flex',flexDirection:'column',justifyContent:'space-between',flex:1,margin:'28px 0 26px',padding:'40px 48px',borderRadius:36,background:'#008080',color:'#FFFFFF'}}>
    <div style={{display:'flex',flexDirection:'column',gap:10}}>
     <div style={{display:'flex',fontFamily:D,fontSize:58,lineHeight:1.05,letterSpacing:-1.5}}>{name}</div>
     <div style={{display:'flex',fontSize:27,color:'#D9EEEC'}}>{plain(by)}</div>
    </div>
    <div style={{display:'flex',flexDirection:'column',gap:20}}>
     <div style={{display:'flex',alignItems:'baseline',justifyContent:'space-between',gap:24}}>
      <span style={{fontFamily:D,fontSize:60,letterSpacing:-1}}>{plain(headline)}</span>
      {p.who&&<span style={{fontFamily:B,fontWeight:700,fontSize:30,color:'#FFFFFF'}}>{plain(p.amount)}</span>}
     </div>
     <div style={{display:'flex',width:'100%',height:14,borderRadius:7,background:'rgba(255,255,255,0.22)'}}>
      <div style={{display:'flex',width:`${Math.max(p.fill>0?3:0,Math.round(p.fill*100))}%`,height:14,borderRadius:7,background:'#FF7A00'}}/>
     </div>
    </div>
   </div>
   <div style={{display:'flex',justifyContent:'space-between',alignItems:'center',fontSize:26}}>
    <span style={{fontWeight:700}}>{t('Never ask “who has paid?” again.')}</span>
    <span style={{color:'#47605F'}}>{t('No app download needed')}</span>
   </div>
  </div>,
  {width:1200,height:630,headers:{'Cache-Control':'public, max-age=300'},
   fonts:[{name:D,data:display,weight:700,style:'normal'},{name:B,data:body,weight:500,style:'normal'},{name:B,data:bodyBold,weight:700,style:'normal'}]},
 );
}
