const fs=require('node:fs'), os=require('node:os'), path=require('node:path');
const {spawn}=require('node:child_process');
const {once}=require('node:events');
const studentPassword='FictionalBrowserStudent123!';
const teacherPassword='FictionalBrowserInstructor123!';
async function startWorkspace({setup=""}={}){
const root=path.resolve(__dirname,'../..');
const privateRoot=fs.mkdtempSync(path.join(os.tmpdir(),'xiaoxi-student-test-'));
const env={...process.env,PYTHONPATH:path.join(root,'src'),HOST:'127.0.0.1',PORT:'0',
  PPT_WEB_ROOT:path.join(root,'src','slidemate','web'),PPT_DECK:'deck.html',PPT_AI_MODE:'operator',
  PPT_CONFIG_PATH:path.join(privateRoot,'absent.json'),CLASSROOM_DATA_DIR:path.join(privateRoot,'classroom'),
  WORKSPACE_AUTH_DB:path.join(privateRoot,'accounts.sqlite3'),
  ALLOWED_HOSTS:'localhost,127.0.0.1,::1',ALLOWED_NETWORKS:'127.0.0.0/8,::1/128',CPP_RUNNER_ENABLED:'0'};
for(const key of Object.keys(env))if(/KEY|TOKEN|PASSWORD|^UNIVERSITY_/i.test(key))delete env[key];
const server=spawn(process.env.PYTHON||'python3',['-u','-B','-c',`
import os
import pymupdf
doc=pymupdf.open()
for title in ['Projection example', 'Try explaining a projection']:
 page=doc.new_page(width=800,height=600)
 page.insert_text((50,80),title,fontsize=24)
 page.insert_text((50,130),'Projection onto a line preserves that line and maps perpendicular vectors to zero.')
doc.save(os.path.join(os.path.dirname(os.environ['WORKSPACE_AUTH_DB']),'fixture.pdf'))
doc.close()
from slidemate.auth import Accounts
from slidemate.teaching import Teaching
accounts=Accounts(os.environ['WORKSPACE_AUTH_DB'])
accounts.seed('${studentPassword}', '${teacherPassword}')
Teaching(accounts,os.environ['PPT_WEB_ROOT']).seed()
${setup}
from slidemate.server.app import main
main()
`],{cwd:root,env,stdio:['ignore','pipe','pipe']});
let log='',stderr='';server.stderr.on('data',d=>{stderr+=d;});
const ready=new Promise((resolve,reject)=>{
  const timeout=setTimeout(()=>reject(Error('Test server startup timed out: '+stderr)),15000);
  server.stdout.on('data',d=>{log+=d;const match=log.match(/Westlake HTML presentation: (http:\/\/[^\s]+)/);if(match){clearTimeout(timeout);resolve(match[1]);}});
  server.once('error',e=>{clearTimeout(timeout);reject(e);});
  server.once('exit',code=>{clearTimeout(timeout);reject(Error('Test server exited: '+code+' '+stderr));});
});

try {
 const base=await ready;
 return {base, privateRoot, pdf:path.join(privateRoot,'fixture.pdf'),
  async close(){
   if(server.exitCode===null){const stopped=once(server,'exit');server.kill('SIGTERM');await stopped;}
   fs.rmSync(privateRoot,{recursive:true,force:true});
  }};
} catch(error) {
 if(server.exitCode===null){const stopped=once(server,'exit');server.kill('SIGTERM');await stopped;}
 fs.rmSync(privateRoot,{recursive:true,force:true});
 throw error;
}
}
module.exports={startWorkspace,studentPassword,teacherPassword};
