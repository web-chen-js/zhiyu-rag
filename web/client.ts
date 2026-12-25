import {createParser} from 'eventsource-parser'
export async function api(url:string,opts?:RequestInit){
 const r=await fetch('/api/'+url,opts)
 const data=await r.json()
 if(!r.ok)throw new Error(typeof data.detail==='string'?data.detail:'操作失败，请检查输入')
 return data
}

export async function streamChat(options:RequestInit, onData:(event:string|undefined,data:string)=>void){
   const response=await fetch('/api/chat',options)
   if(!response.ok||!response.body)throw Error('请求未成功，请检查服务状态')
   // 一次读取可能收到半个汉字、半条消息或多条消息。解码和 SSE 分帧分别处理。
   const parser=createParser({onEvent:({event,data})=>onData(event,data)})

   const reader=response.body.pipeThrough(new TextDecoderStream()).getReader()
   while(true){
     const {value,done}=await reader.read()
     if(done)break
     parser.feed(value)
   }
}
