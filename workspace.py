"""Persistent assets: an analysis and its model are one immutable version."""
import copy,hashlib,json,re,uuid
if __package__:
 from .core import compile_asset,person_parts,fingerprint,person_geometry
 from .anchors import validate_catalog
 from .scene_motion import is_freeform,scene_model
 from .suspended_vehicle import is_suspended,model_from_parameters
else:
 from core import compile_asset,person_parts,fingerprint,person_geometry
 from anchors import validate_catalog
 # Standalone workspace imports are also used by the CPU domain tests.
 from scene_motion import is_freeform,scene_model
 from suspended_vehicle import is_suspended,model_from_parameters

def uid():return 'a'+uuid.uuid4().hex[:10]
def new_project(name):
 return {'version':1,'id':uuid.uuid4().hex,'name':name,'revision':0,'duration':10,'assets':[], 'rough':'','refinements':[],'takes':[],'selected_take':None,'job':None,
 'config':{'base_url':'http://127.0.0.1:1234/v1','text_model':'','vision_model':'','api_key_env':'','timeout_s':240}}
def asset(project,identifier):
 return next(a for a in project['assets'] if a['id']==identifier)
def add_asset(project,label,kind,image):
 if kind not in ('person','prop','scene'):raise ValueError('Choose person, prop or scene.')
 if len(project['assets'])>=24:raise ValueError('At most 24 assets per project.')
 colors=['#ed518c','#35cfd5','#f0bd45','#9271db','#71b16d','#d9814a','#b7d94a','#4c80d9','#d94c87','#4bd99e','#c77dce','#8c9cad']
 a={'id':uid(),'label':label.strip()[:80] or kind,'type':kind,'image':image,'role_color':colors[sum(a['type']=='person' for a in project['assets'])%len(colors)],'enabled':True,'versions':[],'selected_version':None,'approved_version':None}
 project['assets'].append(a);return a
def anchor_ids(a,analysis):
 if a['type']=='person':return []
 if a['type']=='scene':
  cat=copy.deepcopy(analysis['geometry']);validate_catalog(cat)
  anchors=cat['anchors']
  for p in anchors:p['id']=a['id']+'_'+p['id'][:22]
  return anchors
 g=analysis['geometry'];return [{'id':a['id'],'kind':g['kind'],'pos':[0,0],'size':g['size'],'yaw':g.get('yaw',0),'color':g['color'],'evidence':analysis['description'],'cues':[analysis['description']],'confidence':'medium','geometry_basis':'estimated'}]
def model_from_analysis(a,analysis):
 if not isinstance(analysis.get('description'),str) or not analysis['description'].strip():raise ValueError('An asset needs a description.')
 if a['type'] in ('scene','prop') and is_freeform(analysis):return scene_model(analysis)
 if a['type']=='scene' and is_suspended(analysis):return model_from_parameters(analysis)
 if a['type']=='person':
  geometry=analysis.get('geometry',{});person_geometry(geometry)
  parts=person_parts(a['role_color'],geometry)
  return {'observed':analysis['description'],'parts':parts,'anchors':{'head':parts[1]['pos'],'front':parts[4]['pos'],'ground':[0,0,0]}}
 anchors=anchor_ids(a,analysis);validate_catalog({'version':1,'scene_id':a['id'],'anchors':anchors})
 dummy={'id':'dummy','color':'#ffffff','keys':[{'t':0,'pos':[0,0],'yaw':0},{'t':2,'pos':[0,0],'yaw':0}]}
 model=compile_asset({'version':1,'duration':2,'actors':[dummy],'props':anchors});model['parts']=model['parts'][len(person_parts('#ffffff')):];model['observed']=analysis['description'];return model
def add_version(project,identifier,analysis,source):
 a=asset(project,identifier);model=model_from_analysis(a,analysis)
 v={'id':uid(),'description':analysis['description'],'analysis':copy.deepcopy(analysis),'model':model,'source':source}
 a['versions'].append(v)
 if a['selected_version'] is None:a['selected_version']=v['id']
 return v
def choose_version(project,identifier,version):
 a=asset(project,identifier)
 if not any(v['id']==version for v in a['versions']):raise ValueError('Unknown asset version.')
 a['selected_version']=version
 a['approved_version']=version
def selected(a):
 return next((v for v in a['versions'] if v['id']==a['selected_version']),None)

def description_text(project):
 return '\n\n'.join([project.get('rough','')]+[str(t) for t in project.get('refinements',[]) if t]).strip()

def set_description(project,text):
 if not isinstance(text,str) or not text.strip():raise ValueError('Enter the full shot description.')
 if len(text)>8000:raise ValueError('The shot description must be at most 8000 characters. Shorten it and retry; submissions are never truncated.')
 project['rough']=text;project['refinements']=[]
def basis(project):
 return fingerprint({'assets':[(a['id'],a['selected_version']) for a in project['assets'] if a['enabled']], 'rough':project['rough'],'duration':float(project.get('duration',10)),'refinements':project['refinements']})
def current_take(project):
 return next((t for t in project['takes'] if t['id']==project['selected_take'] and t['basis']==basis(project)),None)
def choose_take(project,identifier):
 t=next(t for t in project['takes'] if t['id']==identifier)
 if 'intent' in t:
  versions=dict(t['intent']['asset_versions'])
  for a in project['assets']:
   a['enabled']=a['id'] in versions
   if a['enabled']:choose_version(project,a['id'],versions[a['id']])
  project['rough']=t['intent']['rough'];project['refinements']=list(t['intent']['refinements']);project['duration']=t['layout']['duration']
 if t['basis']!=basis(project):raise ValueError('This take belongs to unavailable inputs; preview it or generate a new take.')
 project['selected_take']=identifier
def bundle(project):
 people=[];anchors=[];props=[];manifest=[];scenes=0;models=[];freeform=False
 for a in project['assets']:
  if not a['enabled']:continue
  v=selected(a)
  if not v or a.get('approved_version')!=v['id']:raise ValueError('Generate and choose a model for '+a['label'])
  manifest.append({'id':a['id'],'label':a['label'],'type':a['type'],'description':v['description'],'role_color':a['role_color']})
  models.append({'id':a['id'],'label':a['label'],'type':a['type'],'model':copy.deepcopy(v['model'])})
  if a['type']=='person':
   if v['analysis'].get('geometry'):manifest[-1]['geometry']=person_geometry(v['analysis']['geometry'])
   people.append(manifest[-1])
  elif a['type']=='scene':
   if is_freeform(v['analysis']) or is_suspended(v['analysis']):freeform=True
   else:anchors+=anchor_ids(a,v['analysis'])
   scenes+=1
  elif is_freeform(v['analysis']):freeform=True
  else:props+=anchor_ids(a,v['analysis'])
 if scenes>1:raise ValueError('Select one scene at a time.')
 if len(people)>12:raise ValueError('At most 12 roles.')
 if len(anchors)+len(props)>12:raise ValueError('At most 12 combined landmarks/props in this version.')
 result={'people':people,'props':props,'catalog':{'version':1,'scene_id':'workspace','anchors':anchors} if anchors else None,'manifest':manifest}
 if freeform or (models and not people):result['models']=models
 return result
