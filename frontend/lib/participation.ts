import {request} from './api';
import type {TenderOutcome} from './tenderOutcome';
export type Participation={outcome?:TenderOutcome|null;id:number;title:string;category:string;phase:string;bidding_end:string;reveal_end:string;bid_states:string[];questions:number;unanswered:number;saved:boolean;viewed_at:string|null;won:boolean};
export type Task={tender_id:number;title:string;text:string;href:string;deadline:string|null};
export type Page<T>={items:T[];total:number};
export type Clarification={id:number;tender_id:number;title:string;question:string;answer:string|null;created_at:string;answered_at:string|null;open:boolean};
export const participationFor=(id:number)=>request<Participation>(`/my/participation/${id}`);
export const participationPage=(query:URLSearchParams)=>request<Page<Participation>>(`/my/participation?${query}`);
export const actionCentre=()=>request<Page<Task>>('/my/action-centre');
