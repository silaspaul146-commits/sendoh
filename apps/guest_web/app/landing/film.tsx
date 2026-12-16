'use client';
import {useRef,useState} from 'react';
import type {Lang} from '../i18n';
import {translate} from '../i18n';

/** The demo film, hosted here in 1080p. Nothing downloads until someone presses play. */
export function Film({lang}:{lang:Lang}){
 const [playing,setPlaying]=useState(false);
 const video=useRef<HTMLVideoElement>(null);
 return <div className="film">
  <video ref={video} src={`/landing/demo-${lang}.mp4`} poster={`/landing/${lang}-demo.webp`} preload="none" playsInline controls={playing}
   width={1920} height={1080} aria-label={translate(lang,'Sendoh demo film')}/>
  {!playing&&<button type="button" className="film-play" onClick={()=>{setPlaying(true);void video.current?.play();}}>
   <span><svg width="34" height="34" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M8 5v14l11-7z"/></svg></span>
   <strong>{translate(lang,'Play the film')}</strong>
  </button>}
 </div>;
}
