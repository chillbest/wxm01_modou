const key=location.pathname.split('/').pop();
const status=document.querySelector('#parse-status');
async function poll(){
 try{
  const response=await fetch('/api/batches/'+key),batch=await response.json();
  document.title=batch.display_filename||batch.filename||'解析状态';
  if(batch.rows?.length){location.reload();return;}
  const message=batch.error||({queued:'等待解析…',parsing:'正在解析，首批10条完成后自动显示审核表…',ready:'解析完成，共0条'}[batch.state]||batch.state);
  status.textContent=[message,batch.source_issue].filter(Boolean).join('。');
  if(!['ready','failed'].includes(batch.state))setTimeout(poll,1500);
 }catch{status.textContent='连接中断，稍后重试…';setTimeout(poll,3000);}
}
poll();
