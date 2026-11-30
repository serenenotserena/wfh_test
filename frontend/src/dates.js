// Calendar dates in the business timezone (Malaysia, UTC+8), independent of
// the viewer's machine clock/timezone — so "today" and "this month" always
// agree with the backend.
const TZ = "Asia/Kuala_Lumpur";

// "YYYY-MM-DD" for today in Malaysia (en-CA formats dates as ISO).
export const todayMYT = () => new Date().toLocaleDateString("en-CA", { timeZone: TZ });

// "YYYY-MM" for the current month in Malaysia.
export const currentMonthMYT = () => todayMYT().slice(0, 7);
