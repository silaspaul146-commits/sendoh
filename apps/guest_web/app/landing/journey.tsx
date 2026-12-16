'use client';
import {useEffect,useRef,useState} from 'react';
import {Phone} from './phone';

export type Step={who:string;title:string;text:string;src:string;alt:string;web?:boolean};

/** Wide screens: one phone stays in view and changes as you read. Narrow screens: each step shows its own phone. */
export function Journey({steps}:{steps:Step[]}){
 const [active,setActive]=useState(0);
 const list=useRef<HTMLOListElement>(null);
 useEffect(()=>{
  const items=[...(list.current?.children??[])];
  const seen=new IntersectionObserver(entries=>{
   for(const entry of entries)if(entry.isIntersecting)setActive(items.indexOf(entry.target));
  },{rootMargin:'-45% 0px -45% 0px'});
  items.forEach(item=>seen.observe(item));
  return ()=>seen.disconnect();
 },[]);
 return <div className="jr">
  <ol className="jr-steps" ref={list}>
   {steps.map((step,i)=><li key={step.src} className={i===active?'on':''}>
    <p className="jr-who">{step.who}</p>
    <h3>{step.title}</h3>
    <p>{step.text}</p>
    <Phone src={step.src} alt={step.alt} web={step.web} className="jr-inline"/>
   </li>)}
  </ol>
  <div className="jr-stage" aria-hidden="true">
   <div className="jr-stack">{steps.map((step,i)=><Phone key={step.src} src={step.src} alt="" web={step.web} className={i===active?'on':''}/>)}</div>
  </div>
 </div>;
}
