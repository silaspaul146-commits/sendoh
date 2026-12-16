/** A phone around a real screen. `web` adds the browser bar a guest sees. Sizes follow the phone's own width. */
export function Phone({src,alt,web=false,priority=false,className=''}:{src:string;alt:string;web?:boolean;priority?:boolean;className?:string}){
 return <div className={`ph ${className}`}>
  <div className="ph-screen">
   <div className="ph-status" aria-hidden="true"><span>10:00</span><i/></div>
   {web&&<div className="ph-url" aria-hidden="true"><span>sendoh.vercel.app/c/…</span></div>}
   {/* Already sized and compressed for this frame. */}
   <img src={src} alt={alt} width={780} height={web?1520:1688} loading={priority?'eager':'lazy'} fetchPriority={priority?'high':'auto'}/>
  </div>
 </div>;
}
