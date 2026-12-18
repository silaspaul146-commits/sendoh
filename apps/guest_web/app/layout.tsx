import './style.css';
import type {Metadata, Viewport} from 'next';
import {LangProvider} from './lang';
import {getLang} from './server-lang';
import {landingFonts} from './fonts';

const siteUrl=process.env.NEXT_PUBLIC_SITE_URL??'https://sendoh.vercel.app';
const copy={
 en:{title:'Sendoh · Organize money. Together.',description:'Collect from a group with one link, ask a friend to pay you back, or pay the person next to you. Sendoh keeps track of money between people in Cameroon, for MTN MoMo and Orange Money.',social:'Never ask “who has paid?” again. One link for the group, and a list that updates itself.'},
 fr:{title:'Sendoh · Organisez l’argent. Ensemble.',description:'Collectez auprès d’un groupe avec un seul lien, demandez à un ami de vous rembourser ou payez la personne à côté de vous. Sendoh suit l’argent entre les personnes au Cameroun, pour MTN MoMo et Orange Money.',social:'Ne demandez plus jamais « qui a payé ? » Un lien pour le groupe, et une liste qui se met à jour toute seule.'},
}
export async function generateMetadata():Promise<Metadata>{
 const c=copy[await getLang()];
 return {
  metadataBase:new URL(siteUrl),
  title:{default:c.title,template:'%s · Sendoh'},
  description:c.description,
  applicationName:'Sendoh',
  verification:{google:'PvBmCQJVWMxyjK-kuk40C-GX0mNjb8o0__ClLV_8GPY'},
  // Inner pages stay out of search; the landing page opts in itself.
  robots:{index:false,follow:false},
  openGraph:{type:'website',url:'/',siteName:'Sendoh',title:c.title,description:c.social,
   images:[{url:'/opengraph-image',width:1200,height:630,alt:'Sendoh'}]},
  twitter:{card:'summary_large_image',title:c.title,description:c.social,images:['/opengraph-image']},
 };
}
export const viewport:Viewport={width:'device-width',initialScale:1,themeColor:'#FBF9F6'};
export default async function Layout({children}:{children:React.ReactNode}){
 const lang=await getLang();
 return <html lang={lang}><body className={landingFonts}><LangProvider lang={lang}>{children}</LangProvider></body></html>;
}
