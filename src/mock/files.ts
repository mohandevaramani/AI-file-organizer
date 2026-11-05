import type {FileItem,Session} from '../types';
export const initialFiles:FileItem[]=[
{id:'1',name:'IMG_20240512.jpg',size:'2.4 MB',type:'JPG',folder:'Travel / Photos',newName:'Goa_Beach_Sunset.jpg',confidence:'High',subject:'Goa trip',snippet:'A warm sunset over the shoreline with people walking along the beach.'},
{id:'2',name:'notes_final_v3.pdf',size:'840 KB',type:'PDF',folder:'Downloads',newName:'C_Programming_Notes.pdf',confidence:'High',subject:'C Programming',snippet:'Pointers, arrays, loops and memory allocation — chapter revision notes.'},
{id:'3',name:'scan_0041.pdf',size:'1.1 MB',type:'PDF',folder:'Downloads',newName:'Invoice_March_2024.pdf',confidence:'Medium',subject:'Invoices',snippet:'Tax invoice dated March 18, 2024. Total amount ₹12,450.'},
{id:'4',name:'VID_8821.mp4',size:'18.6 MB',type:'MP4',folder:'Camera',newName:'Family_Birthday.mp4',confidence:'High',subject:'Family',snippet:'A short video from a birthday celebration.'},
{id:'5',name:'resume_latest.docx',size:'126 KB',type:'DOCX',folder:'Desktop',newName:'Aarav_Sharma_Resume.docx',confidence:'High',subject:'Resumes',snippet:'Professional profile, experience and education details.'},
{id:'6',name:'IMG_20240512_copy.jpg',size:'2.4 MB',type:'JPG',folder:'Downloads',newName:'Goa_Beach_Sunset_Copy.jpg',confidence:'Low',subject:'Goa trip',snippet:'Likely duplicate of IMG_20240512.jpg.',duplicate:true},
{id:'7',name:'math_chapter_6.pdf',size:'2.0 MB',type:'PDF',folder:'Downloads',newName:'Maths_Integration_Notes.pdf',confidence:'High',subject:'Maths',snippet:'Integration formulas, solved examples and practice problems.'},
{id:'8',name:'app.jsx',size:'9 KB',type:'JSX',folder:'Desktop',newName:'Dashboard_Component.jsx',confidence:'Medium',subject:'Web Development',snippet:'React component for a dashboard layout.'},
{id:'9',name:'meeting_audio.wav',size:'6.8 MB',type:'WAV',folder:'Recordings',newName:'Project_Meeting_Audio.wav',confidence:'Medium',subject:'Meetings',snippet:'Discussion about the Q3 project roadmap.'},
{id:'10',name:'budget.xlsx',size:'320 KB',type:'XLSX',folder:'Desktop',newName:'Monthly_Budget.xlsx',confidence:'High',subject:'Finance',snippet:'Monthly expense and income spreadsheet.'},
{id:'11',name:'logo-draft.png',size:'560 KB',type:'PNG',folder:'Downloads',newName:'Brand_Logo_Draft.png',confidence:'Medium',subject:'Design',snippet:'A draft brand mark on a transparent background.'},
{id:'12',name:'setup.zip',size:'4.2 MB',type:'ZIP',folder:'Downloads',newName:'Project_Setup.zip',confidence:'Low',subject:'Development',snippet:'Compressed project setup files.'}
];
export const sessions:Session[]=[
{id:'s1',date:'Today, 10:42 AM',folder:'Downloads',count:86,mode:'Content AI',changes:[{from:'notes_final_v3.pdf',to:'C_Programming/C_Programming_Notes.pdf'},{from:'scan_0041.pdf',to:'Invoices/Invoice_March_2024.pdf'},{from:'IMG_20240512.jpg',to:'Travel/Goa_Beach_Sunset.jpg'}]},
{id:'s2',date:'Yesterday, 4:18 PM',folder:'Desktop',count:34,mode:'File Type',changes:[{from:'budget.xlsx',to:'Spreadsheets/budget.xlsx'},{from:'app.jsx',to:'Code/app.jsx'}]},
{id:'s3',date:'Oct 30, 2026',folder:'Work files',count:142,mode:'Content AI',changes:[{from:'contract_final.pdf',to:'Legal/Contract_Final.pdf'}]}
];
export const categoryData=[{name:'Documents',value:42,color:'#4F46E5'},{name:'Images',value:28,color:'#818CF8'},{name:'Videos',value:12,color:'#A5B4FC'},{name:'Audio',value:8,color:'#C4B5FD'},{name:'Code',value:7,color:'#DDD6FE'},{name:'Others',value:3,color:'#E5E7EB'}];
export const initialRules=[{id:1,condition:'Extension is',value:'PDF',folder:'Documents/PDFs',pattern:'{subject}_{date}',enabled:true},{id:2,condition:'Name contains',value:'invoice',folder:'Finance/Invoices',pattern:'{date}_{original_name}',enabled:true},{id:3,condition:'Content about',value:'resume or CV',folder:'Career/Resumes',pattern:'{subject}_{original_name}',enabled:false}];