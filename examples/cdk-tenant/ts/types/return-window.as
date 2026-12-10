// Shared return-window rules, saved in the company's script library as ReturnWindow.
// Tools that decide refunds can reuse these instead of repeating the numbers.
const RETURN_WINDOW_DAYS = 30;
const APPROVAL_OVER_TOTAL = 100;

function withinReturnWindow(daysSinceDelivery) {
  return daysSinceDelivery <= RETURN_WINDOW_DAYS;
}
