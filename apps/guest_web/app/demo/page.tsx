import type {Metadata} from 'next';
import '../landing.css';
import {Brand} from '../components';
import {landingFonts} from '../fonts';
import {translate,type Lang} from '../i18n';
import {Film} from '../landing/film';
import {getLang} from '../server-lang';

export const metadata:Metadata={title:'Demo',alternates:{canonical:'/demo'}};

/** One link to share the film. ?lang=en or ?lang=fr fixes the language; otherwise it follows the reader. */
export default async function Demo({searchParams}:{searchParams:Promise<{lang?:string|string[]}>}){
 const asked=(await searchParams).lang;
 const lang:Lang=asked==='en'||asked==='fr'?asked:await getLang();
 const t=(text:string)=>translate(lang,text);
 return <div className={`lp lp-demo ${landingFonts}`} lang={lang}>
  <header className="lp-nav">
   <a href="/" aria-label={t('Sendoh home')}><Brand/></a>
   <nav className="lp-nav-end" aria-label={t('Language')}>
    <a href="/demo?lang=en" aria-current={lang==='en'?'page':undefined} lang="en">English</a>
    <a href="/demo?lang=fr" aria-current={lang==='fr'?'page':undefined} lang="fr">Français</a>
   </nav>
  </header>
  <main className="lp-wrap">
   <Film key={lang} lang={lang}/>
   <div className="lp-demo-foot">
    <h1>{t('Sendoh in 80 seconds')}</h1>
    <a className="lp-btn" href="/#app">{t('Try the app')}</a>
   </div>
  </main>
 </div>;
}
