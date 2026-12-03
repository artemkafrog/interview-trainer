-- Find customers with at least three paid orders.
-- Return customer_id and the number of paid orders for each customer.
SELECT customer_id, COUNT(*) AS paid_orders
FROM orders
WHERE status = 'paid'
GROUP BY customer_id
HAVING COUNT(*) >= 3;
