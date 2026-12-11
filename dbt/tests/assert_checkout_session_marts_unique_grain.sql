SELECT 'shipping_to_payment' AS mart_name, user_pseudo_id, ga_session_id, COUNT(*) AS row_cnt
FROM {{ ref('shipping_payment_sessions') }}
GROUP BY 1, 2, 3
HAVING COUNT(*) > 1

UNION ALL

SELECT 'payment_to_purchase' AS mart_name, user_pseudo_id, ga_session_id, COUNT(*) AS row_cnt
FROM {{ ref('payment_purchase_sessions') }}
GROUP BY 1, 2, 3
HAVING COUNT(*) > 1
