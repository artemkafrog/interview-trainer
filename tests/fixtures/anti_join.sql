-- Return the IDs of users who have never placed an order.
-- users(id), orders(id, user_id).
SELECT u.id
FROM users AS u
WHERE NOT EXISTS (
    SELECT 1 FROM orders AS o WHERE o.user_id = u.id
);
