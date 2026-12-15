import {createContext, useContext} from 'react'
export type PlanetDesign={biome:string;ocean:string;land:string;detail:string;sky:string;atmosphere:string;ring_color:string;cloud_color:string;stars:number;seed:number;rotation:number;size:number;rings:boolean;ring_tilt:number;moons:number;clouds:number;glow:number;tagline:string;weather:string;ring_style:string}
export type AvatarDesign={skin:string;hair_color:string;suit:string;trim:string;visor:string;background:string;hair:string;headgear:string;accessory:string;expression:string;frame:string;body:string;badge:string;eye_color:string;face:string;freckles:boolean;backpack:boolean}
export type PassportDesign={callsign:string;motto:string;cover:string;ink:string;stamp_color:string;pattern:string;style:string;show_school:boolean;show_level:boolean;show_apples:boolean;show_milestones:boolean}
export type WidgetId='welcome'|'planet'|'stats'|'neuton'|'activities'|'guide'|'history'|'passport'
export type PortalDesign={background:string;accent:string;surface:string;density:string;corners:string;order:WidgetId[];hidden:WidgetId[];widths:Record<WidgetId,number>}
export type Customization={planet:PlanetDesign;avatar:AvatarDesign;passport:PassportDesign;portal:PortalDesign}
export type Placement={id:string;item:string;x:number;y:number;scale:number;rotation:number;tint:string;flip:boolean}
export type World={name:string;palette:string;avatar:string;placements:Placement[];unlocked:string[];catalogue:{id:string;label:string;icon:string;points:number}[];points:number;customization:Customization;defaults:Customization}
export type WorldPatch={name?:string;placements?:Placement[];customization?:Partial<Customization>}
export const WorldContext=createContext<{world:World|null;error:string;save:(patch:WorldPatch)=>Promise<World>;reload:()=>void;studio:string|null;openStudio:(tab:string|null)=>void}|null>(null)
export function useWorld(){const value=useContext(WorldContext);if(!value)throw new Error('World provider is missing.');return value}
const positions=[[32,27],[48,23],[64,28],[76,39],[24,43],[42,43],[60,46],[75,57],[29,61],[44,65],[60,67],[48,82]]
export function normalizeWorld(raw:World):World{return {...raw,placements:raw.placements.map((v,i)=>{const p=v as Placement&{slot?:number};if(p.slot==null)return p;const [x,y]=positions[p.slot]||[50,50];return {id:'legacy-'+i,item:p.item,x:50+(x-50)*.48,y:50+(y-50)*.66,scale:1,rotation:0,tint:'#3157ff',flip:false}})}}
