import { useEffect, useRef, useState, type ReactNode } from "react";
import { Activity, ArrowRight, ChartNoAxesCombined, ChevronRight, CircleDollarSign, Database, FlaskConical, FolderOpen, LayoutDashboard, ListFilter, Menu, Plus, RefreshCw, ShieldCheck, SlidersHorizontal, Trash2, Wallet } from "lucide-react";
import { Area, AreaChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Button } from "./components/ui/button";
import { Card } from "./components/ui/card";

type Row = Record<string, any>;
type Rule = {field:string;operator:string;value:number};
type Strategy = {schema_version:number;name:string;description:string;universe:string[];entry_conditions:Rule[];exit_conditions:Rule[];entry_logic:string;exit_logic:string;sort_by:string;ascending:boolean;max_positions:number;allocation_method:string;max_weight:number;cash_reserve:number;stop_loss:number|null;take_profit:number|null;rebalance_days:number;optimization_lookback:number;risk_free_rate:number};
type Meta = {sources:Record<string,{start:string;end:string;tickers:string[];coverage?:Record<string,{start:string;end:string}>}>;strategy:Strategy;indicators:Record<string,[string,number]>;boolean_fields:string[];methods:Record<string,string>;symbols:Row[]};
type Page = "market"|"screen"|"builder"|"library"|"backtest"|"optimize"|"allocation"|"validation"|"baseline"|"paper"|"manual";
type Go = (p:Page)=>void;
const sourceLabels:Row={historical:"기존 과거 데이터",sample:"가상 테스트 데이터",latest:"최신 갱신 데이터"};
const names:Row={ticker:"종목",date:"날짜",signal_date:"신호일",close:"종가 ($)",adj_close:"수정 종가",volume:"거래량",return_1:"1일 수익률",return_20:"20일 수익률",return_60:"60일 수익률",rsi_14:"RSI (14일)",initial_cash:"초기 투자금",final_equity:"최종 평가금액",total_return:"누적 수익률",cagr:"연환산 수익률",annualized_volatility:"연환산 변동성",sharpe_ratio:"샤프 비율",max_drawdown:"최대 낙폭",total_transaction_cost:"총 거래비용",annualized_turnover:"연환산 회전율",rebalance_count:"리밸런싱 횟수",trading_days:"거래일 수",side:"매매",quantity:"수량",price:"가격 ($)",fee:"거래비용",reason:"사유",target_weight:"목표 비중",regime:"시장 상황",days:"일수",strategy_return:"전략 수익률",benchmark_return:"SPY 수익률",mean_daily_return:"평균 일수익률",win_rate:"승률",value:"후보 값",error:"오류",weight:"투자 비중",expected_return:"기대수익률",volatility:"변동성",return_contribution:"수익 기여도",risk_contribution:"위험 기여도",risk_contribution_pct:"위험 기여 비율",method:"모델",price_cents:"가격 (센트)",timestamp:"시세 기준 시각",previous_session:"직전 거래일",stock_id:"종목 ID",equity:"평가금액",cash:"현금",market_value:"주식 평가액",daily_return:"일수익률",cumulative_return:"누적 수익률",drawdown:"낙폭",transaction_cost:"거래비용",turnover:"회전율",strategy:"전략"};
const percentKeys=new Set(["return_1","return_20","return_60","total_return","cagr","annualized_volatility","max_drawdown","annualized_turnover","target_weight","strategy_return","benchmark_return","mean_daily_return","win_rate","weight","expected_return","volatility","return_contribution","risk_contribution","risk_contribution_pct","daily_return","cumulative_return","drawdown","turnover"]);
const money=(n:any)=>n==null?"—":Number(n).toLocaleString("en-US",{style:"currency",currency:"USD",maximumFractionDigits:2});
const pct=(n:any)=>n==null?"—":(Number(n)*100).toFixed(2)+"%";
const num=(n:any)=>n==null?"—":Number(n).toLocaleString("ko-KR",{maximumFractionDigits:3});
const date=(s:any)=>String(s??"").slice(0,10);
const errorText=(e:unknown)=>e instanceof Error?e.message:String(e);
const sideNames:Row={BUY:"매수",SELL:"매도",buy:"매수",sell:"매도",stop_loss:"손절",take_profit:"익절",indicator:"지표 조건",rebalance:"리밸런싱",equal_weight:"동일 비중",minimum_variance:"최소 분산",maximum_sharpe:"최대 샤프",risk_parity:"위험 균등",SPY_benchmark:"SPY 비교 지수",buy_hold:"매수 후 보유",momentum:"모멘텀",benchmark:"SPY 비교 지수","60_40":"60/40"};
async function api<T=any>(action:string,body:Row={}):Promise<T>{
 const response=await fetch("/api/"+action,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
 const data=await response.json();
 if(!response.ok)throw Error(data.error||"요청 실패");
 return data as T;
}
function Field({label,children}:{label:string;children:ReactNode}){return <label className="field"><span>{label}</span>{children}</label>}
function Notice({children,kind=""}:{children:ReactNode;kind?:string}){return <div className={"notice "+kind} role={kind==="error"?"alert":"status"}>{children}</div>}
function Metric({label,value,note,tone}:{label:string;value:string|number;note?:string;tone?:string}){return <Card><div className="metric-label">{label}</div><div className={"metric-value "+(tone||"")}>{value}</div>{note&&<div className="metric-note">{note}</div>}</Card>}
function Table({rows,columns,labels={}}:{rows:Row[];columns?:string[];labels?:Row}){
 if(!rows?.length)return <div className="empty">표시할 데이터가 없습니다.</div>;
 const keys=columns||Object.keys(rows[0]);
 const cell=(k:string,v:any)=>v==null?"—":typeof v==="boolean"?(v?"예":"아니오"):k==="date"||k==="signal_date"?date(v):typeof v==="number"?(percentKeys.has(k)?pct(v):num(v)):sideNames[v]||String(v);
 return <div className="table-wrap"><table><thead><tr>{keys.map(k=><th key={k}>{labels[k]||names[k]||k}</th>)}</tr></thead><tbody>{rows.map((r,i)=><tr key={i}>{keys.map(k=><td key={k}>{cell(k,r[k])}</td>)}</tr>)}</tbody></table></div>
}
function Download({data,name,label="JSON 다운로드"}:{data:any;name:string;label?:string}){return <Button variant="outline" onClick={()=>{const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:"application/json"}));const a=document.createElement("a");a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)}}>{label}</Button>}
function useRequest<T>(){
 const [data,setData]=useState<T|null>(null),[busy,setBusy]=useState(false),[error,setError]=useState("");
 const run=async(action:string,body:Row={})=>{setBusy(true);setError("");setData(null);try{const v=await api<T>(action,body);setData(v);return v}catch(e){setError(errorText(e));return null}finally{setBusy(false)}};
 return {data,busy,error,run,clear:()=>{setData(null);setError("")}};
}
function Status({req}:{req:{busy:boolean;error:string}}){return <>{req.busy&&<Notice>요청 처리 중입니다.</Notice>}{req.error&&<Notice kind="error">{req.error}</Notice>}</>}
function Heading({title,description,children}:{title:string;description:string;children?:ReactNode}){return <header className="heading"><div><div className="eyebrow">QUANT RESEARCH WORKSPACE</div><h1>{title}</h1><p className="muted">{description}</p></div>{children}</header>}
function Chart({rows,series,format="money"}:{rows:Row[];series:{key:string;name:string;color:string}[];format?:"money"|"percent"|"number"}){
 const fmt=format==="money"?money:format==="percent"?pct:num;
 if(!rows.length)return <div className="empty">차트 데이터가 없습니다.</div>;
 return <div className="chart"><ResponsiveContainer width="100%" height="100%"><LineChart data={rows} margin={{left:10,right:12,top:12,bottom:0}}><CartesianGrid stroke="#e2e8f0" strokeDasharray="3 3" vertical={false}/><XAxis dataKey="date" tickFormatter={date} minTickGap={42} tick={{fontSize:11}}/><YAxis tickFormatter={fmt} width={82} tick={{fontSize:11}} domain={["auto","auto"]}/><Tooltip labelFormatter={date} formatter={(v:any,n:any)=>[fmt(v),n]}/><Legend/>{series.map(s=><Line key={s.key} type="monotone" dataKey={s.key} name={s.name} stroke={s.color} strokeWidth={2.3} dot={false} connectNulls={false} isAnimationActive={false}/>)}</LineChart></ResponsiveContainer></div>
}
function Universe({meta,s,set}:{meta:Meta;s:Strategy;set:(s:Strategy)=>void}){return <div className="chips">{meta.symbols.map(r=>{const t=String(r.ticker),on=s.universe.includes(t);return <button key={t} type="button" aria-pressed={on} className={"chip "+(on?"selected":"")} onClick={()=>{const u=on?s.universe.filter(x=>x!==t):[...s.universe,t];set({...s,universe:u,max_positions:Math.max(1,Math.min(s.max_positions,u.length))})}}>{t}</button>})}</div>}
function Rules({meta,rules,onChange,title}:{meta:Meta;rules:Rule[];onChange:(r:Rule[])=>void;title:string}){
 const [field,setField]=useState("return_20"),[operator,setOperator]=useState(">="),[value,setValue]=useState(5);
 const bool=meta.boolean_fields.includes(field);
 return <Card title={title} description="지표와 비교 기준을 조합합니다."><div className="grid3"><Field label="지표"><select value={field} onChange={e=>{const k=e.target.value;setField(k);setOperator(meta.boolean_fields.includes(k)?"==":">=");setValue(meta.boolean_fields.includes(k)?1:5)}}>{Object.entries(meta.indicators).map(([k,[label]])=><option key={k} value={k}>{label}</option>)}</select></Field><Field label="비교"><select value={operator} onChange={e=>setOperator(e.target.value)}>{(bool?["==","!="]:[">",">=","<","<=","==","!="]).map(x=><option key={x}>{x}</option>)}</select></Field><Field label="기준값">{bool?<select value={value} onChange={e=>setValue(Number(e.target.value))}><option value={1}>발생</option><option value={0}>미발생</option></select>:<input type="number" step="any" value={value} onChange={e=>setValue(Number(e.target.value))}/>}</Field></div><div className="inline mt-3"><Button onClick={()=>onChange([...rules,{field,operator,value}])}><Plus size={16}/> 조건 추가</Button><Button variant="ghost" disabled={!rules.length} onClick={()=>onChange([])}>전체 삭제</Button></div></Card>
}
function RuleList({meta,rules,onChange}:{meta:Meta;rules:Rule[];onChange?:(r:Rule[])=>void}){return <div className="stack">{rules.length?rules.map((r,i)=><div className="condition" key={i}><span>{meta.indicators[r.field]?.[0]||r.field} {r.operator} {meta.boolean_fields.includes(r.field)?(r.value?"발생":"미발생"):r.value}</span>{onChange&&<Button variant="ghost" size="sm" aria-label={"조건 "+(i+1)+" 삭제"} onClick={()=>onChange(rules.filter((_,j)=>j!==i))}><Trash2 size={14}/></Button>}</div>):<p className="muted">추가한 조건 없음</p>}</div>}
function Summary({meta,s,set}:{meta:Meta;s:Strategy;set?:(s:Strategy)=>void}){return <Card className="sticky" title="현재 전략" description={s.name}><div className="stack"><div><div className="metric-label">매수 조건 · {s.entry_logic==="AND"?"모두 충족":"하나 이상 충족"}</div><RuleList meta={meta} rules={s.entry_conditions} onChange={set?r=>set({...s,entry_conditions:r}):undefined}/></div><div className="divider"/><div><div className="metric-label">매도 조건 · {s.exit_logic==="AND"?"모두 충족":"하나 이상 충족"}</div><RuleList meta={meta} rules={s.exit_conditions} onChange={set?r=>set({...s,exit_conditions:r}):undefined}/></div><div className="divider"/><p className="muted">{s.universe.join(", ")}</p><div className="grid2"><div><div className="metric-label">최대 보유</div><strong>{s.max_positions}종목</strong></div><div><div className="metric-label">재선정</div><strong>{s.rebalance_days}거래일</strong></div><div><div className="metric-label">종목당 최대</div><strong>{pct(s.max_weight)}</strong></div><div><div className="metric-label">최소 현금</div><strong>{pct(s.cash_reserve)}</strong></div></div><p className="muted">{meta.methods[s.allocation_method]} · 손절 {s.stop_loss==null?"미설정":pct(s.stop_loss)} · 익절 {s.take_profit==null?"미설정":pct(s.take_profit)}</p></div></Card>}
type Common={meta:Meta;s:Strategy;set:(s:Strategy)=>void;go:Go;source:string;setSource:(s:string)=>void};
function Source({meta,source,setSource}:{meta:Meta;source:string;setSource:(s:string)=>void}){return <Field label="분석 데이터"><select value={source} onChange={e=>setSource(e.target.value)}>{Object.keys(meta.sources).map(k=><option key={k} value={k}>{sourceLabels[k]}</option>)}</select></Field>}
function Ranking({meta,s,set}:{meta:Meta;s:Strategy;set:(s:Strategy)=>void}){return <div className="grid3"><Field label="순위 기준"><select value={s.sort_by} onChange={e=>set({...s,sort_by:e.target.value})}>{Object.entries(meta.indicators).map(([k,[v]])=><option key={k} value={k}>{v}</option>)}</select></Field><Field label="정렬 방향"><select value={String(s.ascending)} onChange={e=>set({...s,ascending:e.target.value==="true"})}><option value="false">높은 값 우선</option><option value="true">낮은 값 우선</option></select></Field><Field label="최대 종목 수"><input type="number" min={1} max={Math.max(1,s.universe.length)} value={s.max_positions} onChange={e=>set({...s,max_positions:Number(e.target.value)})}/></Field></div>}
function SymbolManager({meta,s,set,setSource,onReload,onSelect}:Common&{onReload:()=>Promise<void>;onSelect:(ticker:string)=>void}){
 const [ticker,setTicker]=useState(""),[start,setStart]=useState("2020-01-01"),[info,setInfo]=useState<Row|null>(null),[added,setAdded]=useState<Row|null>(null),[busy,setBusy]=useState(false),[error,setError]=useState(""),[include,setInclude]=useState(true);
 const [paperTicker,setPaperTicker]=useState(""),[port,setPort]=useState(8082),[account,setAccount]=useState("strategy_user"),[confirmed,setConfirmed]=useState(false),[paperStatus,setPaperStatus]=useState("");
 const search=async()=>{setBusy(true);setError("");setInfo(null);setAdded(null);try{setInfo(await api<Row>("symbol_lookup",{ticker}))}catch(e){setError(errorText(e))}finally{setBusy(false)}};
 const register=async()=>{if(!info||info.registered)return;setBusy(true);setError("");try{const result=await api<Row>("symbol_register",{ticker:info.ticker,start});setAdded(result);setInfo(result);setPaperTicker(result.ticker);await onReload();if(include&&!s.universe.includes(result.ticker))set({...s,universe:[...s.universe,result.ticker]});if(meta.sources.historical){setSource("historical");onSelect(result.ticker)}}catch(e){setError(errorText(e))}finally{setBusy(false)}};
 const enable=async()=>{setBusy(true);setError("");setPaperStatus("");try{const result=await api<Row>("symbol_paper_enable",{ticker:paperTicker,port,account,confirmed});setPaperStatus(result.ticker+" · 모의 서버 등록 확인 완료")}catch(e){setError(errorText(e))}finally{setBusy(false)}};
 return <Card title="종목 관리" description={"등록 "+meta.symbols.length+"개 · 미국 USD 주식 및 ETF · 최대 30개"}>
 <div className="stack">
 <div className="toolbar"><Field label="티커 심볼"><input value={ticker} placeholder="예: TSLA, META, QQQ" disabled={busy} onChange={e=>{setTicker(e.target.value.toUpperCase());setInfo(null);setAdded(null);setError("")}}/></Field><Button disabled={busy||!ticker.trim()} onClick={search}>종목 검색</Button></div>
 {info&&<div className="notice"><strong>{info.name} ({info.ticker})</strong><p>{info.asset_class} · {info.currency} · {info.registered?"등록된 종목":info.exchange}</p></div>}
 {info&&!info.registered&&<><Field label="과거 데이터 수집 시작일"><input type="date" value={start} onChange={e=>setStart(e.target.value)} disabled={busy}/></Field><label className="check"><input type="checkbox" checked={include} onChange={e=>setInclude(e.target.checked)} disabled={busy}/> 현재 전략 투자 대상에 추가</label><Button disabled={busy||!start} onClick={register}>종목 등록 및 데이터 수집</Button></>}
 {added&&<Notice kind="success">{added.ticker} 등록 완료 · {added.start} ~ {added.end} · {num(added.rows)}개 일봉 수집. 기존 과거 데이터와 겹치는 기간부터 백테스트에 사용됩니다.</Notice>}
 <details className="lab-details"><summary>등록 종목 및 과거 데이터 범위</summary><Table rows={meta.symbols.map(x=>({...x,start:meta.sources.historical?.coverage?.[x.ticker]?.start,end:meta.sources.historical?.coverage?.[x.ticker]?.end}))} columns={["stock_id","ticker","name","asset_class","start","end"]} labels={{name:"종목명",asset_class:"자산 유형",start:"수집 시작일",end:"수집 종료일"}}/></details>
 <details className="lab-details"><summary>모의 거래 서버에 종목 추가</summary><div className="stack"><Notice kind="warn">실행 중인 전용 모의 서버에만 추가합니다. 기존 계좌와 종목을 덮어쓰지 않습니다. 서버는 최신 코드로 다시 빌드하고 시장 시뮬레이션이 정지된 상태여야 합니다. 신규 종목의 가상 재고는 100,000주입니다.</Notice><div className="grid3"><Field label="등록 종목"><select value={paperTicker} onChange={e=>setPaperTicker(e.target.value)} disabled={busy}><option value="">선택</option>{meta.symbols.map(x=><option key={x.ticker} value={x.ticker}>{x.ticker}</option>)}</select></Field><Field label="서버 포트"><input type="number" value={port} onChange={e=>setPort(Number(e.target.value))} disabled={busy}/></Field><Field label="기존 모의 계좌 ID"><input value={account} onChange={e=>setAccount(e.target.value)} disabled={busy}/></Field></div><label className="check"><input type="checkbox" checked={confirmed} onChange={e=>setConfirmed(e.target.checked)}/> 전용 모의 서버 사용 확인</label><Button variant="outline" disabled={busy||!confirmed||!paperTicker||!account.trim()} onClick={enable}>모의 서버에 종목 등록</Button>{paperStatus&&<Notice kind="success">{paperStatus}</Notice>}</div></details>
 {busy&&<Notice>종목 정보 또는 데이터를 수집 중입니다.</Notice>}{error&&<Notice kind="error">{error}</Notice>}
 </div></Card>
}
function Market(props:Common&{onReload:()=>Promise<void>}){
 const {meta,source,setSource,go}=props;
 const [ticker,setTicker]=useState("SPY");const req=useRequest<Row>();
 useEffect(()=>{void req.run("market",{source,ticker})},[source,ticker]);
 const row=req.data?.snapshot?.find((x:Row)=>x.ticker===ticker);
 useEffect(()=>{if(!meta.sources[source]?.tickers.includes(ticker))setTicker(meta.sources[source]?.tickers[0]||"SPY")},[meta,source,ticker]);
 return <><Heading title="시장 현황" description="미국 주식 및 ETF의 가격 흐름과 주요 지표를 확인합니다."><Button onClick={()=>go("screen")}>종목 검색 <ArrowRight size={15}/></Button></Heading><div className="hero"><div><h2>시장 탐색부터 전략 검증까지</h2><p>데이터로 투자 가설을 세우고 검증한 후 모의 계좌에서 실행합니다.</p></div><Button variant="outline" onClick={()=>go("builder")}>새 전략 만들기</Button></div><SymbolManager {...props} onSelect={setTicker}/><Card><div className="toolbar"><Source {...{meta,source,setSource}}/><Field label="종목"><select value={ticker} onChange={e=>setTicker(e.target.value)}>{meta.sources[source]?.tickers.map(t=><option key={t}>{t}</option>)}</select></Field><Button variant="outline" disabled={req.busy} onClick={()=>req.run("market",{source,ticker})}><RefreshCw size={15}/> 새로고침</Button></div></Card>{source==="sample"&&<Notice kind="warn">가상의 테스트 데이터입니다. 실제 투자 성과를 나타내지 않습니다.</Notice>}<Status req={req}/>{req.data&&<><div className="grid4"><Metric label={ticker+" 최근 종가"} value={money(row?.close)} note={date(req.data.date)}/><Metric label="1일 수익률" value={pct(row?.return_1)}/><Metric label="20일 수익률" value={pct(row?.return_20)}/><Metric label="RSI" value={num(row?.rsi_14)}/></div><Card title={ticker+" 가격 추이"} description="수정 종가 및 이동평균 · 최대 252거래일"><Chart rows={req.data.history} series={[{key:"adj_close",name:"수정 종가",color:"#2563eb"},{key:"sma_20",name:"20일 이동평균",color:"#16a34a"},{key:"sma_60",name:"60일 이동평균",color:"#d97706"}]}/></Card><Card title="전체 종목 지표"><Table rows={req.data.snapshot}/></Card></>}</>
}
function Screen(props:Common){
 const {meta,s,set,source,setSource,go}=props;const req=useRequest<Row[]>();const [asOf,setAsOf]=useState(meta.sources[source]?.end||"");
 useEffect(()=>{setAsOf(meta.sources[source]?.end||"");req.clear()},[source]);
 return <><Heading title="종목 검색" description="내가 원하는 투자 조건으로 종목을 찾아 전략으로 연결합니다."/><div className="layout-builder"><div className="stack"><Card title="투자 대상"><div className="toolbar"><Source {...{meta,source,setSource}}/><Field label="기준일"><input type="date" value={asOf} onChange={e=>setAsOf(e.target.value)}/></Field></div><div className="mt-4"><Universe {...{meta,s,set}}/></div></Card><Rules meta={meta} rules={s.entry_conditions} onChange={r=>set({...s,entry_conditions:r})} title="검색 조건"/><Card title="종목 순위"><Ranking {...{meta,s,set}}/><Field label="조건 결합"><select value={s.entry_logic} onChange={e=>set({...s,entry_logic:e.target.value})}><option value="AND">모두 충족 (AND)</option><option value="OR">하나 이상 충족 (OR)</option></select></Field><div className="inline mt-3"><Button disabled={req.busy} onClick={()=>req.run("screen",{strategy:s,source,date:asOf})}>종목 검색 실행</Button><Button variant="outline" onClick={()=>go("builder")}>이 조건으로 전략 만들기 <ArrowRight size={15}/></Button></div></Card></div><Summary {...{meta,s,set}}/></div><Status req={req}/>{req.data&&<Card title="검색 결과" description={req.data.length+"종목 · 마지막 실행 결과"}><Table rows={req.data} labels={Object.fromEntries(Object.entries(meta.indicators).map(([k,[v]])=>[k,v]))}/></Card>}</>
}
function Builder({meta,s,set,go,source,setSource}:Common){
 const saveReq=useRequest<Row>();
 const n=(key:keyof Strategy,label:string,scale=1,min=0,step=1)=><Field label={label}><input type="number" min={min} step={step} value={Number(s[key])*scale} onChange={e=>set({...s,[key]:Number(e.target.value)/scale})}/></Field>;
 const [section,setSection]=useState<"rules"|"basic"|"allocation"|"risk">("basic");
 const [settings,setSettings]=useState(()=>initialSettings(meta,source));
 const [run,setRun]=useState<{result:Row;strategy:Strategy;source:string;settings:Settings}|null>(null);
 const [previous,setPrevious]=useState<{result:Row;strategy:Strategy;source:string;settings:Settings}|null>(null);
 const [running,setRunning]=useState(false),[error,setError]=useState("");
 const inFlight=useRef(false);
 const currentSignature=JSON.stringify({strategy:s,source,settings});
 const stale=!!run&&currentSignature!==JSON.stringify({strategy:run.strategy,source:run.source,settings:run.settings});
 const changeSource=(next:string)=>{setSource(next);setSettings(initialSettings(meta,next))};
 const executeBacktest=async()=>{
  if(inFlight.current)return;
  inFlight.current=true;setRunning(true);setError("");
  const snapshot={strategy:JSON.parse(JSON.stringify(s)) as Strategy,source,settings:{...settings}};
  try{
   const result=await api<Row>("backtest",{...snapshot.settings,source:snapshot.source,strategy:snapshot.strategy});
   setPrevious(run);setRun({...snapshot,result});
  }catch(e){setError(errorText(e))}finally{inFlight.current=false;setRunning(false)}
 };
 const comparable=!!run&&!!previous&&run.source===previous.source&&JSON.stringify(run.settings)===JSON.stringify(previous.settings);
 const delta=comparable?run!.result.summary.total_return-previous!.result.summary.total_return:null;
 return <>
  <Heading title="전략 설계 및 백테스트" description="조건을 수정하고 같은 화면에서 투자 성과와 위험을 확인합니다."><Button variant="outline" onClick={()=>go("library")}>전략 보관함</Button></Heading>
  <div className="lab-workbench">
   <div className="lab-controls">
   <section className="lab-editor" aria-label="전략 설정">
    <div className="lab-editor-header"><div><h2>전략 설정</h2><p className="muted">{s.name||"이름 없는 전략"}</p></div><span className="status">{s.entry_conditions.length+s.exit_conditions.length}개 조건</span></div>
    <div className="lab-editor-body stack">
        <p className="muted">
          1단계부터 순서대로 전략을 설정하세요.
        </p>
        
     <div className="tabs lab-tabs">{([
  ["basic","1. 기본정보"],
  ["rules","2. 매매 조건"],
  ["allocation","3. 투자 비중"],
  ["risk","4. 위험 관리"],
] as const).map(([key,label]) => (
  <button
    type="button"
    key={key}
    className={"tab "+(section===key?"active":"")}
    aria-pressed={section===key}
    onClick={()=>setSection(key)}
  >
    {label}
  </button>
))}</div>
     {section==="rules"&&<>
       <Rules meta={meta} rules={s.entry_conditions} onChange={r=>set({...s,entry_conditions:r})} title="02 매수 조건"/>
       <RuleList meta={meta} rules={s.entry_conditions} onChange={r=>set({...s,entry_conditions:r})}/>
       <Field label="매수 조건 결합"><select value={s.entry_logic} onChange={e=>set({...s,entry_logic:e.target.value})}><option value="AND">모두 충족</option><option value="OR">하나 이상 충족</option></select></Field>
       <Rules meta={meta} rules={s.exit_conditions} onChange={r=>set({...s,exit_conditions:r})} title="03 매도 조건"/>
       <RuleList meta={meta} rules={s.exit_conditions} onChange={r=>set({...s,exit_conditions:r})}/>
       <Field label="매도 조건 결합"><select value={s.exit_logic} onChange={e=>set({...s,exit_logic:e.target.value})}><option value="AND">모두 충족</option><option value="OR">하나 이상 충족</option></select></Field>
     </>}
     {section==="basic"&&<Card title="01 기본 정보"><div className="stack"><Field label="전략 이름"><input value={s.name} onChange={e=>set({...s,name:e.target.value})}/></Field><Field label="설명"><textarea value={s.description} onChange={e=>set({...s,description:e.target.value})}/></Field><Universe {...{meta,s,set}}/></div></Card>}
     {section==="allocation"&&<Card title="04 종목 선정 및 자산배분"><div className="stack"><div className="grid2">{(["entry_logic","exit_logic"] as const).map(k=><Field key={k} label={k==="entry_logic"?"매수 조건 결합":"매도 조건 결합"}><select value={s[k]} onChange={e=>set({...s,[k]:e.target.value})}><option value="AND">모두 충족</option><option value="OR">하나 이상 충족</option></select></Field>)}</div><Ranking {...{meta,s,set}}/><Field label="비중 결정 방식"><select value={s.allocation_method} onChange={e=>set({...s,allocation_method:e.target.value})}>{Object.entries(meta.methods).map(([k,v])=><option value={k} key={k}>{v}</option>)}</select></Field><div className="grid3">{n("max_weight","종목당 최대 비중 (%)",100,0.01,.1)}{n("cash_reserve","최소 현금 비중 (%)",100,0,.1)}{n("optimization_lookback","최적화 학습 기간 (일)",1,3)}</div></div></Card>}
     {section==="risk"&&<Card title="05 위험 관리 및 재선정"><div className="grid2">{(["stop_loss","take_profit"] as const).map(k=><Field key={k} label={k==="stop_loss"?"손절률 (%) · 비워두면 미적용":"익절률 (%) · 비워두면 미적용"}><input type="number" min=".01" step=".1" value={s[k]==null?"":s[k]!*100} onChange={e=>set({...s,[k]:e.target.value===""?null:Number(e.target.value)/100})}/></Field>)}{n("rebalance_days","재선정 주기 (거래일)",1,1)}{n("risk_free_rate","무위험 수익률 (%)",100,0,.1)}</div></Card>}
     <details className="lab-details"><summary>전체 전략 요약</summary><Summary {...{meta,s,set}}/></details>
    </div>
    <div className="lab-editor-footer stack">
     <div className="inline"><Button variant="outline" disabled={saveReq.busy} onClick={()=>saveReq.run("save",{strategy:s})}>전략 저장</Button><Download data={s} name="strategy.json"/></div>
     <Status req={saveReq}/>{saveReq.data&&<Notice kind="success">전략 보관함에 저장했습니다.</Notice>}
    </div>
   </section>
   <section className="lab-backtest-settings" aria-label="백테스트 설정">
    <Card title="백테스트 설정" description="전략을 검증할 데이터와 실행 환경을 지정하세요.">
     <div className="stack">
      <Period meta={meta} source={source} setSource={changeSource} settings={settings} setSettings={setSettings}/>
      {source==="sample"&&<Notice kind="warn">가상 데이터입니다. 장기 지표는 이력이 부족할 수 있습니다.</Notice>}
      <Button className="w-full" size="lg" disabled={running} onClick={executeBacktest}>{running?"백테스트 실행 중…":run?"백테스트 다시 실행":"백테스트 실행"} <ArrowRight size={16}/></Button>
      <p className="muted">위 전략과 백테스트 설정을 기준으로 실행합니다.</p>
     </div>
    </Card>
   </section>
   </div>
   <section className="lab-results stack" aria-label="백테스트 결과">
    <div className="lab-result-header"><div><h2>백테스트 결과</h2><p className="muted">{run?run.strategy.name+" · "+run.settings.start+" ~ "+run.settings.end:"전략 설정 후 실행하세요."}</p></div>{run&&<span className="status">{stale?"이전 결과":"실행 완료"}</span>}</div>
    {running&&<Notice>백테스트를 실행하고 있습니다. 기존 결과는 유지됩니다.</Notice>}
    {error&&<Notice kind="error">{error}</Notice>}
    {stale&&<Notice kind="warn">현재 전략 또는 검증 설정이 변경되었습니다. 아래 결과는 마지막 실행 당시의 설정으로 계산된 값입니다. 다시 실행하세요.</Notice>}
    {!run?<Card className="lab-empty"><div className="lab-empty-icon"><ChartNoAxesCombined size={32}/></div><h2>전략의 성과를 확인해 보세요</h2><p className="muted">왼쪽에서 조건과 투자 기간을 설정한 뒤 백테스트를 실행하면 순수익금, 수익률, 최대 낙폭, SPY 비교 차트가 여기에 표시됩니다.</p></Card>:<>
     {delta!==null&&<Card title="직전 실행과 비교" description="동일 데이터 종류, 기간, 초기 자금, 수수료 기준"><div className="grid2"><div><div className="metric-label">수익률 변화</div><div className={"metric-value "+(delta>=0?"positive":"negative")}>{delta>=0?"+":""}{(delta*100).toFixed(2)}%p</div></div><div><div className="metric-label">직전 → 현재 수익률</div><strong>{pct(previous!.result.summary.total_return)} → {pct(run.result.summary.total_return)}</strong></div></div></Card>}
     <Result result={run.result}/>
     <details className="lab-details"><summary>마지막 실행에 사용된 전략 설정</summary><Summary meta={meta} s={run.strategy}/><p className="muted">데이터: {sourceLabels[run.source]} · 초기 투자금: {money(run.settings.capital)} · 거래비용: {pct(run.settings.fee)}</p><Download data={{strategy:run.strategy,source:run.source,settings:run.settings}} name="backtest-config.json"/></details>
     <div className="inline"><Button disabled={stale||running} onClick={()=>go("optimize")}>파라미터 최적화</Button><Button variant="outline" disabled={stale||running} onClick={()=>go("paper")}>모의 투자로 이동</Button></div>
    </>}
   </section>
  </div>
 </>
}
function Library({meta,s,set,go}:Common){
 const req=useRequest<{records:Record<string,Strategy>;errors:string[]}>();const [message,setMessage]=useState("");const [busy,setBusy]=useState(false);
 useEffect(()=>{void req.run("library")},[]);
 async function change(action:string,b:Row){setBusy(true);try{await api(action,b);setMessage("변경 사항을 저장했습니다.");await req.run("library")}catch(e){setMessage(errorText(e))}finally{setBusy(false)}}
 return <><Heading title="전략 보관함" description="전략을 저장하고 불러오거나 기존 설정을 업데이트합니다."><Button disabled={busy} onClick={()=>change("save",{strategy:s})}>현재 전략 새로 저장</Button></Heading><Card title="전략 가져오기"><Field label="전략 JSON 파일"><input type="file" accept=".json,application/json" onChange={async e=>{const f=e.target.files?.[0];if(f)try{const value=JSON.parse(await f.text());await api("validate_strategy",{strategy:value});set(value);go("builder")}catch(err){setMessage(errorText(err))}}}/></Field></Card>{message&&<Notice>{message}</Notice>}<Status req={req}/>{req.data?.errors.map(e=><Notice key={e} kind="warn">{e}</Notice>)}{req.data&&Object.entries(req.data.records).length===0&&<Card><div className="empty">저장된 전략이 없습니다.</div></Card>}<div className="grid2">{Object.entries(req.data?.records||{}).map(([id,c])=><Card key={id} title={c.name} description={c.description||"전략 설명 없음"}><p className="muted">{c.universe.join(", ")} · 매수 조건 {c.entry_conditions.length}개 · 매도 조건 {c.exit_conditions.length}개</p><div className="inline mt-3"><Button onClick={()=>{set(c);go("builder")}}>편집</Button><Button variant="outline" onClick={()=>{set(c);go("backtest")}}>검증</Button><Button variant="outline" onClick={()=>{set(c);go("paper")}}>모의 투자</Button><Button variant="ghost" disabled={busy} onClick={()=>{if(window.confirm("현재 설정으로 덮어쓸까요?"))void change("save",{strategy:s,id})}}>덮어쓰기</Button><Button variant="ghost" disabled={busy} onClick={()=>{if(window.confirm("이 전략을 삭제할까요?"))void change("delete",{id})}}>삭제</Button><Download data={c} name={id+".json"}/></div></Card>)}</div></>
}
type Settings={start:string;end:string;capital:number;fee:number};
function initialSettings(meta:Meta,source:string):Settings{
 const bounds=meta.sources[source];const a=new Date(bounds.start),b=new Date(bounds.end);
 const start=new Date(a.getTime()+(b.getTime()-a.getTime())*.35).toISOString().slice(0,10);
 return {start,end:bounds.end,capital:100000,fee:.001}
}
function Period({meta,source,setSource,settings,setSettings}:{meta:Meta;source:string;setSource:(s:string)=>void;settings:Settings;setSettings:(v:Settings)=>void}){return <div className="stack"><Source {...{meta,source,setSource}}/><div className="grid4"><Field label="시작일"><input type="date" value={settings.start} onChange={e=>setSettings({...settings,start:e.target.value})}/></Field><Field label="종료일"><input type="date" value={settings.end} onChange={e=>setSettings({...settings,end:e.target.value})}/></Field><Field label="초기 투자금 ($)"><input type="number" min="1" step="1000" value={settings.capital} onChange={e=>setSettings({...settings,capital:Number(e.target.value)})}/></Field><Field label="편도 거래비용 (%)"><input type="number" min="0" max="5" step=".01" value={settings.fee*100} onChange={e=>setSettings({...settings,fee:Number(e.target.value)/100})}/></Field></div></div>}
function Result({result,holdout=false}:{result:Row;holdout?:boolean}){
 const s=result.summary,b=result.benchmark.summary,h=result.history as Row[],benchmark=result.benchmark.history as Row[];
 const bm=new Map(benchmark.map(r=>[date(r.date),r]));
 const series=h.map(r=>({...r,benchmark:bm.get(date(r.date))?.equity,benchmark_dd:bm.get(date(r.date))?.drawdown}));
 const [tab,setTab]=useState("regimes");
 const profit=s.final_equity-s.initial_cash;
 return <><div className="grid4"><Metric label="순수익금" value={money(profit)} tone={profit>=0?"positive":"negative"}/><Metric label="누적 수익률" value={pct(s.total_return)} note={"SPY 대비 "+num((s.total_return-b.total_return)*100)+"%p"}/><Metric label="최대 낙폭" value={pct(s.max_drawdown)} tone="negative"/><Metric label="최종 평가금액" value={money(s.final_equity)}/></div><Card title="투자금이 어떻게 변했나요?" description="내 전략과 SPY 매수 후 보유 비교"><Chart rows={series} series={[{key:"equity",name:"내 전략",color:"#2563eb"},{key:"benchmark",name:"SPY",color:"#94a3b8"}]}/></Card><Card title="결과를 얼마나 신뢰할 수 있나요?" description="수익률만으로 판단하지 않고 위험, 비용, 표본 기간을 함께 확인합니다."><div className="grid3"><Metric label="샤프 비율" value={num(s.sharpe_ratio)}/><Metric label="거래일 수" value={num(s.trading_days)}/><Metric label="총 거래비용" value={money(s.total_transaction_cost)}/></div><div className="mt-4"><Notice kind={holdout?"":"warn"}>{holdout?"학습 구간에서 선정한 파라미터를 별도 구간에서 평가했습니다. 검증 구간을 반복 탐색하면 과적합될 수 있습니다.":"과거 시뮬레이션이며 독립적인 표본 외 검증 결과는 아닙니다."} 전일 신호 → 다음 거래일 종가, 수정주가·소수점 수량·수수료 반영. 세금, 슬리피지, 상장폐지 편향은 미반영.</Notice></div></Card><Card title="상세 분석" action={<Download data={result} name="backtest-result.json"/>}><div className="tabs mb-4">{Object.entries({regimes:"시장 상황별",risk:"위험 및 비용",trades:"거래 내역",weights:"비중 이력"}).map(([k,v])=><button className={"tab "+(tab===k?"active":"")} key={k} onClick={()=>setTab(k)}>{v}</button>)}</div>{tab==="regimes"?<><p className="muted mb-3">직전까지의 SPY 60거래일 수익률 기준: +5% 초과 상승, -5% 미만 하락, 나머지 횡보.</p><Table rows={result.regimes||[]}/></>:tab==="risk"?<><Chart rows={series} format="percent" series={[{key:"drawdown",name:"내 전략 낙폭",color:"#bd3347"},{key:"benchmark_dd",name:"SPY 낙폭",color:"#94a3b8"}]}/><Table rows={Object.keys(s).map(k=>({"지표":names[k]||k,"내 전략":percentKeys.has(k)?pct(s[k]):num(s[k]),"SPY":percentKeys.has(k)?pct(b[k]):num(b[k])}))}/></>:<Table rows={result[tab]||[]}/>}</Card></>
}
function Research({meta,s,set,source,setSource,go,optimize=false}:Common&{optimize?:boolean}){
 const [settings,setSettings]=useState(()=>initialSettings(meta,source));const req=useRequest<Row>();
 const [field,setField]=useState("rebalance_days"),[values,setValues]=useState("5,10,21");
 const [split,setSplit]=useState(settings.start);
 useEffect(()=>{const v=initialSettings(meta,source);setSettings(v);setSplit(new Date((new Date(v.start).getTime()+new Date(v.end).getTime())/2).toISOString().slice(0,10));req.clear()},[source]);
 const fields:Row={rebalance_days:"리밸런싱 주기 (일)",max_positions:"최대 종목 수",stop_loss:"손절률 (%)",take_profit:"익절률 (%)",max_weight:"최대 종목 비중 (%)",cash_reserve:"최소 현금 (%)"};
 s.entry_conditions.forEach((r,i)=>{if(!meta.boolean_fields.includes(r.field))fields["entry:"+i]="매수 조건 "+(i+1)+": "+meta.indicators[r.field][0]});
 const run=()=>{let v=values.split(",").filter(x=>x.trim()).map(x=>Number(x));if(["stop_loss","take_profit","max_weight","cash_reserve"].includes(field))v=v.map(x=>x/100);void req.run(optimize?"optimize":"backtest",{...settings,source,strategy:s,field,values:v,split})};
 return <><Heading title={optimize?"파라미터 최적화":"내 전략 검증"} description={optimize?"학습 구간과 독립 검증 구간을 분리해 후보 설정을 비교합니다.":"얼마나 벌었는지, 그 결과를 얼마나 믿을 수 있는지 확인합니다."}><Button variant="outline" onClick={()=>go("builder")}>전략 수정</Button></Heading><div className="layout-builder"><Card title="검증 설정" description="데이터, 투자 기간, 비용을 지정하세요."><Period {...{meta,source,setSource,settings,setSettings}}/>{optimize&&<div className="grid3 mt-4"><Field label="독립 검증 시작일"><input type="date" value={split} onChange={e=>setSplit(e.target.value)}/></Field><Field label="변경할 파라미터"><select value={field} onChange={e=>{setField(e.target.value);setValues(e.target.value==="rebalance_days"?"5,10,21":"")}}>{Object.entries(fields).map(([k,v])=><option value={k} key={k}>{v}</option>)}</select></Field><Field label="후보 값 (쉼표 구분)"><input value={values} onChange={e=>setValues(e.target.value)}/></Field></div>}<Button className="mt-4 w-full" size="lg" disabled={req.busy} onClick={run}>{optimize?"학습 및 독립 검증 실행":"백테스트 실행"}</Button></Card><Summary {...{meta,s}}/></div>{source==="sample"&&<Notice kind="warn">가상 데이터입니다. 60일 이상 지표에는 충분한 학습 이력이 없을 수 있습니다. 20일 수익률 등 짧은 지표를 사용하세요.</Notice>}<Status req={req}/>{req.data&&(optimize?<><Card title="학습 구간 후보 비교"><Table rows={req.data.table}/></Card><Heading title="선정 전략의 독립 검증" description="마지막 실행 결과"/><Result result={req.data.result} holdout/><div className="inline"><Button onClick={()=>{set(req.data!.winner);go("builder")}}>선정 전략 적용</Button><Download data={req.data.winner} name="optimized-strategy.json"/></div></>:<><Result result={req.data}/><div className="inline"><Button onClick={()=>go("optimize")}>파라미터 최적화</Button><Button variant="outline" onClick={()=>go("paper")}>모의 투자로 이동</Button></div></>)}</>
}
function Allocation({meta,s,set,source,setSource,validation=false}:Common&{validation?:boolean}){
 const [settings,setSettings]=useState(()=>initialSettings(meta,source)),[method,setMethod]=useState("equal_weight"),[cap,setCap]=useState(100),[split,setSplit]=useState(settings.start),[lookback,setLookback]=useState(20),[mode,setMode]=useState("walk_forward"),[weights,setWeights]=useState<Record<string,number>>({});
 const req=useRequest<Row>();
 useEffect(()=>{const v=initialSettings(meta,source);setSettings(v);setSplit(new Date((new Date(v.start).getTime()+new Date(v.end).getTime())/2).toISOString().slice(0,10));req.clear()},[source]);
 const run=()=>void req.run(validation?"validation":"allocation",{...settings,source,strategy:s,method,cap:cap/100,split,lookback,mode,weights:Object.fromEntries(s.universe.map(t=>[t,(weights[t]??100/s.universe.length)/100]))});
 return <><Heading title={validation?"자산배분 표본 외 검증":"포트폴리오 비중 최적화"} description={validation?"이전 데이터로 비중을 추정하고 미래 구간에서 평가합니다.":"보유 종목의 수익, 위험, 상관관계를 기준으로 투자 비중을 계산합니다."}/><Card title="분석 설정"><div className="stack"><Period {...{meta,source,setSource,settings,setSettings}}/><Universe {...{meta,s,set}}/><div className="grid3">{validation?<><Field label="검증 방식"><select value={mode} onChange={e=>setMode(e.target.value)}><option value="walk_forward">순차 검증</option><option value="out_of_sample">고정 비중 표본 외 검증</option></select></Field><Field label="검증 시작일"><input type="date" value={split} onChange={e=>setSplit(e.target.value)}/></Field><Field label="학습 기간 (거래일)"><input type="number" min="3" value={lookback} onChange={e=>setLookback(Number(e.target.value))}/></Field></>:<Field label="최적화 방식"><select value={method} onChange={e=>setMethod(e.target.value)}>{Object.entries(meta.methods).map(([k,v])=><option key={k} value={k}>{v}</option>)}<option value="custom">직접 비중 설정</option></select></Field>}<Field label="종목당 최대 비중 (%)"><input type="number" min="1" max="100" value={cap} onChange={e=>setCap(Number(e.target.value))}/></Field></div>{!validation&&method==="custom"&&<div className="grid4">{s.universe.map(t=><Field key={t} label={t+" (%)"}><input type="number" step=".01" min="0" max="100" value={weights[t]??100/s.universe.length} onChange={e=>setWeights({...weights,[t]:Number(e.target.value)})}/></Field>)}</div>}<Button disabled={req.busy} onClick={run}>분석 실행</Button></div></Card><Status req={req}/>{req.data&&(validation?<><Card title="검증 성과 비교"><Table rows={req.data.summary}/></Card><Card title="비중 이력"><Table rows={req.data.weights}/></Card><Card title="성과 이력"><Table rows={req.data.history}/></Card></>:<><div className="grid4"><Metric label="누적 수익률" value={pct(req.data.summary.total_return)}/><Metric label="연환산 변동성" value={pct(req.data.summary.annualized_volatility)}/><Metric label="샤프 비율" value={num(req.data.summary.sharpe_ratio)}/><Metric label="최종 평가금액" value={money(req.data.summary.final_equity)}/></div><Notice kind="warn">동일 구간의 과거 추정치이며 표본 외 검증이 아닙니다. 고정 비중 시뮬레이션, 거래비용 미반영.</Notice><Card title="최적 비중과 수익·위험 기여도"><Table rows={req.data.contributions}/></Card><Card title="평가금액"><Chart rows={req.data.history} series={[{key:"equity",name:"포트폴리오",color:"#2563eb"}]}/></Card><Card title="상관관계"><Table rows={Object.entries(req.data.correlation).map(([ticker,v])=>({ticker,...v as Row}))}/></Card></>)}{req.data&&<Download data={req.data} name="allocation.json"/>}</>
}
function Baseline(){
 const req=useRequest<Row>();useEffect(()=>{void req.run("baseline")},[]);
 return <><Heading title="기본 전략 비교" description="기존 백테스트 및 위험 분석 결과를 조회합니다."/><Status req={req}/>{req.data&&Object.entries(req.data).map(([k,v])=><Card key={k} title={({summary:"전략 요약",history:"성과 이력",risk:"위험 지표",drawdown:"낙폭 이력"} as Row)[k]||k}><Table rows={v}/></Card>)}</>
}
function Paper({s,go,onRefresh}:{s:Strategy;go:Go;onRefresh:()=>Promise<void>}){
 const [account,setAccount]=useState("strategy_user"),[port,setPort]=useState(8081),[mode,setMode]=useState("반자동"),[confirm,setConfirm]=useState(false),[autoRefresh,setAutoRefresh]=useState(false),[armed,setArmed]=useState(false),[interval,setIntervalSec]=useState(300),[quotes,setQuotes]=useState<Row|null>(null),[plan,setPlan]=useState<Row|null>(null),[result,setResult]=useState<Row|null>(null),[busy,setBusy]=useState(false),[error,setError]=useState("");
 const running=useRef(false),active=useRef(true),generation=useRef(0);
 const base={account,port,strategy:s};
 useEffect(()=>{active.current=true;return()=>{active.current=false;generation.current++}},[]);
 useEffect(()=>{setArmed(false);setPlan(null);generation.current++},[account,port,mode,s,confirm,autoRefresh]);
 async function task(action:string,body:Row={},cycle=false){
  if(running.current)return;running.current=true;setBusy(true);setError("");const token=generation.current;
  try{
   if(action==="refresh"){
    const q=await api<Row>("refresh",body);if(!active.current||token!==generation.current)return;setQuotes(q);setPlan(null);await onRefresh();
    if(cycle&&active.current&&token===generation.current&&armed&&confirm&&mode==="자동"){
     const r=await api<Row>("execute",{...base,confirmed:true,automatic:true});if(active.current)setResult(r);
    }
   }else{
    const r=await api<Row>(action,{...base,...body});if(!active.current||token!==generation.current)return;
    if(action==="preview")setPlan(r);else{setResult(r);if(action==="execute")setPlan(null)}
   }
  }catch(e){if(active.current){setError(errorText(e));setArmed(false)}}finally{running.current=false;if(active.current)setBusy(false)}
 }
 useEffect(()=>{if(!autoRefresh)return;const tick=()=>{void task("refresh",{},true)};tick();const id=window.setInterval(tick,interval*1000);return()=>{window.clearInterval(id);generation.current++}},[autoRefresh,armed,interval,account,port,mode,confirm,s]);
 return <><Heading title="전략 모의 투자" description="최신 시세에 전략을 적용해 로컬 모의 계좌에서 매매합니다."><Button variant="outline" onClick={()=>go("manual")}>계좌 등록 및 수동 거래</Button></Heading><Notice kind="warn">실제 증권사 주문이 아닙니다. 전용 C 서버 및 계좌를 사용하세요. 지연된 5분봉 기반이며 정규장 시세가 유효한 경우만 실행합니다. 자동 주문 중 다른 거래를 동시에 실행하지 마세요.</Notice><Card title="운용 설정" description={s.name}><div className="grid3"><Field label="계좌 ID"><input value={account} disabled={armed||busy} onChange={e=>setAccount(e.target.value)}/></Field><Field label="모의 서버 포트"><input type="number" value={port} disabled={armed||busy} onChange={e=>setPort(Number(e.target.value))}/></Field><Field label="운용 모드"><select value={mode} disabled={armed||busy} onChange={e=>setMode(e.target.value)}>{["수동","반자동","자동"].map(x=><option key={x}>{x}</option>)}</select></Field></div><div className="stack mt-4"><label className="check"><input type="checkbox" checked={confirm} onChange={e=>setConfirm(e.target.checked)}/> 전용 모의 계좌 및 서버 사용을 확인했습니다.</label><label className="check"><input type="checkbox" checked={autoRefresh} onChange={e=>setAutoRefresh(e.target.checked)}/> 자동 시세 갱신</label><Field label="갱신 주기 (초)"><select value={interval} onChange={e=>setIntervalSec(Number(e.target.value))}>{[60,120,300].map(x=><option key={x}>{x}</option>)}</select></Field><div className="inline"><Button variant="outline" disabled={busy} onClick={()=>task("refresh")}><RefreshCw size={15}/> 시세 갱신</Button><Button variant="outline" disabled={busy||!quotes||armed} onClick={()=>task("preview")}>매매 신호 계산</Button><Button variant="outline" disabled={busy||!confirm||!quotes||armed} onClick={()=>task("sync",{confirmed:true})}>모의 서버 가격 갱신</Button>{mode==="자동"&&<><Button disabled={busy||!confirm||!autoRefresh||armed} onClick={()=>setArmed(true)}>자동 주문 시작</Button><Button variant="danger" disabled={!armed} onClick={()=>{generation.current++;setArmed(false)}}>자동 주문 중지</Button></>}</div><p className="muted">{armed?"자동 주문 활성화":"자동 주문 비활성화"} · 화면을 벗어나면 새 자동 요청을 중지합니다. 이미 서버로 전달된 주문은 취소되지 않습니다.</p></div></Card>{busy&&<Notice>시세 또는 계좌 요청 처리 중입니다.</Notice>}{error&&<Notice kind="error">{error}</Notice>}{quotes&&<Card title="최신 시세" description={"완료 일봉 기준 "+date(quotes.signal_date)}><Table rows={quotes.quotes}/></Card>}{plan&&<><div className="grid3"><Metric label="계좌 평가금액" value={money(plan.equity/100)}/><Metric label="예수금" value={money(plan.cash/100)}/><Metric label="예정 주문" value={plan.orders.length}/></div><Card title="예정 주문" description={"신호일 "+plan.signal_date}><Table rows={plan.orders}/>{mode==="반자동"&&<Button className="mt-4" disabled={busy||!confirm} onClick={()=>task("execute",{confirmed:true,approved:plan})}>주문 승인 및 실행</Button>}{mode==="수동"&&<Button className="mt-4" onClick={()=>go("manual")}>수동 주문 화면</Button>}</Card></>}{result&&<Card title="최근 실행 결과"><pre className="pre">{JSON.stringify(result,null,2)}</pre></Card>}<Button variant="outline" disabled={busy} onClick={()=>task("paper_state")}>계좌별 실행 기록 조회</Button></>
}
function Manual({meta}:{meta:Meta}){
 const [account,setAccount]=useState("strategy_user"),[port,setPort]=useState(8081),[amount,setAmount]=useState(10000),[cashAction,setCashAction]=useState("deposit"),[side,setSide]=useState("buy"),[sid,setSid]=useState(1),[qty,setQty]=useState(1),[price,setPrice]=useState(100),[orderId,setOrderId]=useState(""),[confirmed,setConfirmed]=useState(false);
 const req=useRequest<Row>();const send=(command:string)=>void req.run("manual",{account,port,command});
 return <><Heading title="수동 모의 거래" description="계좌, 보유 종목, 예수금, 지정가 주문을 직접 관리합니다."/><Notice kind="warn">로컬 모의 계좌 전용. 가격은 서버 기준이며 실제 시세와 다를 수 있습니다.</Notice><Card title="계좌 연결"><div className="grid2"><Field label="계좌 ID"><input value={account} onChange={e=>setAccount(e.target.value)}/></Field><Field label="서버 포트"><input type="number" value={port} onChange={e=>setPort(Number(e.target.value))}/></Field></div><div className="inline mt-4">{Object.entries({register:"계좌 등록",balance:"예수금",portfolio:"보유 종목",orders:"미체결 주문",history:"거래 이력",show:"서버 시세"}).map(([k,v])=><Button key={k} variant="outline" disabled={req.busy} onClick={()=>send(k)}>{v}</Button>)}</div></Card><div className="grid2"><Card title="입금 및 출금"><div className="stack"><Field label="구분"><select value={cashAction} onChange={e=>setCashAction(e.target.value)}><option value="deposit">입금</option><option value="withdraw">출금</option></select></Field><Field label="금액 ($)"><input type="number" min=".01" step=".01" value={amount} onChange={e=>setAmount(Number(e.target.value))}/></Field><Button disabled={req.busy||!confirmed} onClick={()=>send(cashAction+" "+Math.round(amount*100))}>입출금 실행</Button></div></Card><Card title="주문 입력"><div className="stack"><Field label="종목"><select value={sid} onChange={e=>setSid(Number(e.target.value))}>{meta.symbols.map(r=><option key={r.stock_id} value={r.stock_id}>{r.ticker}</option>)}</select></Field><div className="grid2"><Field label="매매 방식"><select value={side} onChange={e=>setSide(e.target.value)}>{Object.entries({buy:"즉시 매수",sell:"즉시 매도",limitbuy:"지정가 매수",limitsell:"지정가 매도"}).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></Field><Field label="수량"><input type="number" min="1" value={qty} onChange={e=>setQty(Number(e.target.value))}/></Field></div>{side.startsWith("limit")&&<Field label="지정 가격 ($)"><input type="number" min=".01" step=".01" value={price} onChange={e=>setPrice(Number(e.target.value))}/></Field>}<div className="inline"><Button disabled={req.busy||!confirmed} onClick={()=>send(side+" "+sid+" "+qty+(side.startsWith("limit")?" "+Math.round(price*100):""))}>주문 제출</Button><Button variant="outline" disabled={req.busy} onClick={()=>send("orderbook "+sid)}>호가창</Button></div></div></Card></div><Card title="주문 취소"><div className="toolbar"><Field label="주문 ID"><input value={orderId} onChange={e=>setOrderId(e.target.value)}/></Field><Button variant="outline" disabled={req.busy||!confirmed||!orderId} onClick={()=>send("cancel "+orderId)}>주문 취소</Button></div></Card><label className="check"><input type="checkbox" checked={confirmed} onChange={e=>setConfirmed(e.target.checked)}/> 모의 계좌의 잔고 및 주문을 변경하는 데 동의합니다.</label><Status req={req}/>{req.data&&<Card title="거래 서버 응답" description="금액 단위: 센트 · 서버 원본 응답"><pre className="pre">{req.data.reply}</pre></Card>}</>
}
const navigation=[{title:"01 시장 탐색",items:[["market","시장 현황",LayoutDashboard],["screen","종목 검색",ListFilter]]},{title:"02 전략 설계",items:[["builder","전략 설계·백테스트",SlidersHorizontal],["library","전략 보관함",FolderOpen]]},{title:"03 성과 검증",items:[["optimize","파라미터 최적화",ChartNoAxesCombined],["baseline","기본 전략 비교",Activity]]},{title:"04 자산배분",items:[["allocation","비중 최적화",Database],["validation","표본 외 검증",ShieldCheck]]},{title:"05 모의 투자",items:[["paper","전략 모의 투자",CircleDollarSign],["manual","수동 거래",Wallet]]}] as const;
export default function App(){
 const [meta,setMeta]=useState<Meta|null>(null),[strategy,setStrategy]=useState<Strategy|null>(null),[source,setSource]=useState("sample"),[page,setPage]=useState<Page>("market"),[error,setError]=useState(""),[menu,setMenu]=useState(false);
 const load=async(initial=false)=>{try{const m=await api<Meta>("meta");setMeta(m);if(initial){setStrategy(m.strategy);setSource(m.sources.historical?"historical":m.sources.sample?"sample":Object.keys(m.sources)[0]);}setError("")}catch(e){setError(errorText(e))}};
 useEffect(()=>{void load(true)},[]);
 const go:Go=p=>{setPage(p==="backtest"?"builder":p);setMenu(false);window.scrollTo(0,0)};
 if(!meta||!strategy)return <main className="content"><Heading title="QUANT LAB" description="투자 연구 환경을 연결하고 있습니다."/><Notice kind={error?"error":""}>{error||"API 서버 확인 중"}</Notice><Button onClick={()=>load(true)}>다시 연결</Button></main>;
 if(!meta.sources[source])return <main className="content"><Notice kind="error">사용할 수 있는 시장 데이터가 없습니다.</Notice><Button onClick={()=>load(true)}>다시 확인</Button></main>;
 const props:Common={meta,s:strategy,set:setStrategy,go,source,setSource};
 const screens:Record<Page,ReactNode>={market:<Market {...props} onReload={()=>load(false)}/>,screen:<Screen {...props}/>,builder:<Builder {...props}/>,library:<Library {...props}/>,backtest:<Builder {...props}/>,optimize:<Research key="optimize" {...props} optimize/>,allocation:<Allocation key="allocation" {...props}/>,validation:<Allocation key="validation" {...props} validation/>,baseline:<Baseline/>,paper:<Paper s={strategy} go={go} onRefresh={()=>load(false)}/>,manual:<Manual meta={meta}/>};
 return <div className="shell"><aside className={"sidebar "+(menu?"open":"")}><div className="brand"><span className="brand-mark"><ChartNoAxesCombined size={22}/></span>QUANT LAB</div><nav aria-label="투자 기능">{navigation.map(g=><div key={g.title}><div className="nav-group">{g.title}</div>{g.items.map(([k,label,Icon])=><button key={k} aria-current={page===k?"page":undefined} className={"nav-item "+(page===k?"active":"")} onClick={()=>go(k)}><Icon size={17}/>{label}{page===k&&<ChevronRight className="ml-auto" size={14}/>}</button>)}</div>)}</nav><div className="side-footer">투자 전략 연구 및 모의 운용<br/>미국 주식 · ETF · USD<br/>실제 증권사 주문 미연결</div></aside><div className="workspace"><header className="topbar"><div className="inline"><Button className="mobile-menu" variant="ghost" aria-label="메뉴 열기" onClick={()=>setMenu(!menu)}><Menu size={20}/></Button><small>투자 연구실 / {navigation.find(g=>g.items.some(x=>x[0]===page))?.title.slice(3)}</small></div><div className="inline"><small>현재 전략: <strong>{strategy.name}</strong></small><span className="status"><span className="dot"/> 로컬 연구 환경</span></div></header><main className="content">{error&&<Notice kind="error">{error}</Notice>}{screens[page]}</main></div></div>
}
