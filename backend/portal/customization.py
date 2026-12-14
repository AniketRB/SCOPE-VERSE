"""Bounded, versioned appearance data. No executable styles or markup are stored."""
from copy import deepcopy
import math
import re
from django.core.exceptions import ValidationError

WIDGETS = ['welcome','planet','stats','neuton','activities','guide','history','passport']
DEFAULTS = {
    'planet': {'biome':'continents','ocean':'#27c38f','land':'#b0efb9','detail':'#137e69','sky':'#1c2045','atmosphere':'#a8f7ea','ring_color':'#ffd87c','cloud_color':'#ffffff','stars':65,'seed':42,'rotation':-12,'size':140,'rings':True,'ring_tilt':-22,'moons':1,'clouds':3,'glow':20,'tagline':'A home for every discovery.','weather':'clear','ring_style':'classic'},
    'avatar': {'skin':'#d99b72','hair_color':'#30233e','suit':'#3157ff','trim':'#ffe500','visor':'#b6e5ff','background':'#f6b7d8','hair':'curly','headgear':'helmet','accessory':'none','expression':'happy','frame':'circle','body':'suit','badge':'star','eye_color':'#253d59','face':'oval','freckles':False,'backpack':False},
    'passport': {'callsign':'','motto':'A little curiosity. A world of possibility.','cover':'#3157ff','ink':'#ffffff','stamp_color':'#ffe500','pattern':'orbits','style':'ticket','show_school':True,'show_level':True,'show_apples':True,'show_milestones':True},
    'portal': {'background':'cream','accent':'#3157ff','surface':'#ffffff','density':'comfortable','corners':'square','order':WIDGETS,'hidden':[], 'widths':{'welcome':6,'planet':6,'stats':12,'neuton':12,'activities':8,'guide':4,'history':12,'passport':12}}
}
ENUMS = {
    ('planet','biome'):['continents','craters','bands','archipelago','crystal'],
    ('planet','weather'):['clear','aurora','meteors'],
    ('planet','ring_style'):['classic','double','dashed'],
    ('avatar','hair'):['curly','short','bob','ponytail','bun','braids','none'],
    ('avatar','headgear'):['helmet','cap','antenna','headphones','none'],
    ('avatar','face'):['oval','round','long'],
    ('avatar','accessory'):['none','glasses','earrings','star'],
    ('avatar','expression'):['happy','calm','curious','wink'],
    ('avatar','frame'):['circle','square','hexagon'],
    ('avatar','body'):['suit','hoodie','robot'],
    ('avatar','badge'):['star','apple','planet','lightning'],
    ('passport','pattern'):['orbits','grid','stars','plain'],
    ('passport','style'):['ticket','book','postcard'],
    ('portal','background'):['cream','lavender','mint','rose','night'],
    ('portal','density'):['comfortable','compact'],
    ('portal','corners'):['square','soft','round']
}
RANGES={'stars':(0,100),'seed':(0,10000),'rotation':(-180,180),'size':(95,160),'ring_tilt':(-60,60),'moons':(0,3),'clouds':(0,8),'glow':(0,40)}

def appearance(saved=None):
    result=deepcopy(DEFAULTS)
    for section, values in (saved or {}).items():
        if section in result and isinstance(values,dict): result[section].update(values)
    return result

def validate_customization(saved, patch):
    if not isinstance(patch,dict) or set(patch)-set(DEFAULTS): raise ValidationError('Unknown appearance section.')
    result=appearance(saved)
    for section, values in patch.items():
        if not isinstance(values,dict) or set(values)-set(DEFAULTS[section]): raise ValidationError('Unknown customization option.')
        for key,value in values.items():
            default=DEFAULTS[section][key]
            if (section,key) in ENUMS:
                valid=value in ENUMS[(section,key)] if isinstance(value,str) else False
            elif section=='portal' and key=='order':
                valid=isinstance(value,list) and len(value)==len(WIDGETS) and all(isinstance(v,str) for v in value) and set(value)==set(WIDGETS)
            elif section=='portal' and key=='hidden':
                valid=isinstance(value,list) and all(isinstance(v,str) and v in WIDGETS for v in value) and len(set(value))==len(value)
            elif section=='portal' and key=='widths':
                valid=isinstance(value,dict) and set(value)==set(WIDGETS) and all(type(v) is int and v in (4,6,8,12) for v in value.values())
            elif type(default) is bool:
                valid=type(value) is bool
            elif isinstance(default,str) and default.startswith('#'):
                valid=isinstance(value,str) and re.fullmatch(r'#[0-9a-fA-F]{6}',value) is not None
            elif key in ('callsign','motto','tagline'):
                valid=isinstance(value,str) and len(value)<=({'callsign':40,'motto':160,'tagline':120}[key])
            elif key in RANGES:
                lo,hi=RANGES[key];valid=type(value) in (int,float) and math.isfinite(value) and lo<=value<=hi
                if key in ('stars','seed','moons','clouds'): valid=valid and type(value) is int
            else: valid=False
            if not valid: raise ValidationError(f'Invalid value for {section}: {key}.')
            result[section][key]=deepcopy(value)
    return result

def validate_placements(placements,unlocked):
    if not isinstance(placements,list) or len(placements)>48: raise ValidationError('Place up to 48 objects.')
    clean=[];ids=set();slots=set()
    for p in placements:
        if not isinstance(p,dict) or not isinstance(p.get('item'),str) or p.get('item') not in unlocked: raise ValidationError('Choose an unlocked object.')
        if 'slot' in p:  # Retain compatibility with the initial twelve-position editor.
            if type(p['slot']) is not int or not 0<=p['slot']<12 or p['slot'] in slots: raise ValidationError('Choose a valid, unoccupied position.')
            slots.add(p['slot']);clean.append({'item':p['item'],'slot':p['slot']});continue
        ident=p.get('id')
        if not isinstance(ident,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,48}',ident) or ident in ids: raise ValidationError('Objects need unique identifiers.')
        ids.add(ident)
        obj={'id':ident,'item':p['item']}
        for key,lo,hi,default in [('x',3,97,50),('y',3,97,50),('scale',.4,2.5,1),('rotation',-180,180,0)]:
            v=p.get(key,default)
            if type(v) not in (int,float) or not math.isfinite(v) or not lo<=v<=hi: raise ValidationError('Object position, size, or rotation is out of range.')
            obj[key]=round(v,2)
        tint=p.get('tint','#3157ff')
        if not isinstance(tint,str) or not re.fullmatch(r'#[0-9a-fA-F]{6}',tint): raise ValidationError('Choose a valid object colour.')
        if type(p.get('flip',False)) is not bool: raise ValidationError('Invalid object orientation.')
        obj.update(tint=tint,flip=p.get('flip',False));clean.append(obj)
    return clean
