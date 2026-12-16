'use client';
import {useRef,useState} from 'react';
import {Icon} from '../components';
import {useT} from '../lang';
import {demoEmbedUrl,demoUrl} from './links';

/** The short film, hosted here. Nothing downloads until someone presses play. */
export function Film(){
 const {lang,t}=useT();
 const [playing,setPlaying]=useState(false);
 const video=useRef<HTMLVideoElement>(null);
 return <div className="film">
  <video ref={video} src={`/landing/film-${lang}.mp4`} poster={`/landing/${lang}-poster.webp`} preload="none" playsInline controls={playing}
   width={720} height={1280} aria-label={t('Sendoh in 45 seconds')}/>
  {!playing&&<button type="button" className="film-play" onClick={()=>{setPlaying(true);void video.current?.play();}}>
   <span><svg width="26" height="26" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M8 5v14l11-7z"/></svg></span>
   <strong>{t('Play the film')}</strong>
  </button>}
 </div>;
}

/** The full walkthrough lives on Google Drive; its player only loads when opened. */
export function FullDemo(){
 const {t}=useT();
 const dialog=useRef<HTMLDialogElement>(null);
 const [open,setOpen]=useState(false);
 return <>
  <button type="button" className="lp-btn lp-btn-ghost" onClick={()=>{document.querySelector<HTMLVideoElement>('.film video')?.pause();setOpen(true);dialog.current?.showModal();}}>{t('Watch the full demo')}</button>
  <dialog ref={dialog} className="demo" aria-label={t('Full Sendoh demo')} onClose={()=>setOpen(false)} onClick={e=>{if(e.target===dialog.current)dialog.current.close();}}>
   <div className="demo-bar">
    <a href={demoUrl} target="_blank" rel="noopener">{t('Open in Google Drive')}</a>
    <button type="button" onClick={()=>dialog.current?.close()} aria-label={t('Close')}><Icon name="close" size={22}/></button>
   </div>
   {open&&<iframe src={demoEmbedUrl} title={t('Full Sendoh demo')} allow="autoplay; fullscreen" allowFullScreen/>}
  </dialog>
 </>;
}
