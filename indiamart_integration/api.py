from __future__ import unicode_literals
import frappe
from frappe.utils import today
from frappe import _
import json
import requests

@frappe.whitelist()
def add_source_lead():
	lead_sources = ['Indiamart - Call', 'Indiamart - Buy Lead', 'Indiamart - Direct', 'Indiamart - Whatsapp', 'Indiamart Catalogue']
	for type in lead_sources:
		if not frappe.db.exists(type):
			doc=frappe.get_doc(dict(
				doctype = "Lead Source",
				source_name = type
			)).insert(ignore_permissions=True)
		if doc:
			frappe.msgprint(_("Lead Source Added For " + type))
		else:
			frappe.msgprint(_(type + " Lead Source Already Available"))

@frappe.whitelist()
def sync_india_mart_lead(from_cron, from_date = None, to_date = None):
	try:
		india_mart_setting = frappe.get_doc("IndiaMart Setting","IndiaMart Setting")
		if (not india_mart_setting.url
			or not india_mart_setting.key):
				frappe.throw(
					msg=_('URL, Key mandatory for Indiamart API Call. Please set them and try again.'),
					title=_('Missing Setting Fields')
				)

		if from_cron == 1:
			req = get_request_url_cron(india_mart_setting)
		else:
			req = get_request_url(india_mart_setting)
		
		res = requests.get(url=req, timeout=30)
		
		if res.text:
			count = 0
			_data = json.loads(res.text)
			if not _data['STATUS'] == 'SUCCESS':
				frappe.throw(_data['MESSAGE'])
			else:
				for row in _data['RESPONSE']:
					doc = add_lead(row)
					if doc:
						count += 1
				if from_cron == 1:
					try:
						frappe.db.set_default('indiamart_last_sync', str(frappe.utils.now()))
						frappe.db.commit()
					except Exception:
						frappe.log_error(frappe.get_traceback(), 'IndiaMART: mark update failed')
			if not count == 0:
				frappe.msgprint(_("{0} Lead Created").format(count))

	except Exception as e:
		frappe.log_error(frappe.get_traceback(), _("India Mart Sync Error"))

def get_request_url(india_mart_setting):
	req = str(india_mart_setting.url)+"?glusr_crm_key="+str(india_mart_setting.key)+'&start_time='+str(india_mart_setting.from_date)+'&end_time='+str(india_mart_setting.to_date)
	return req

def get_request_url_cron(india_mart_setting):
	from frappe.utils import now_datetime, add_to_date, get_datetime
	fmt = "%d-%b-%Y%H:%M:%S"
	end = now_datetime()
	last = frappe.db.get_default("indiamart_last_sync")
	start = get_datetime(last) if last else add_to_date(end, hours=-2)
	if (end - start).total_seconds() > 7 * 86400:
		start = add_to_date(end, days=-7)
	start = add_to_date(start, minutes=-2)
	return (str(india_mart_setting.url) + "?glusr_crm_key=" + str(india_mart_setting.key)
		+ "&start_time=" + start.strftime(fmt) + "&end_time=" + end.strftime(fmt))

@frappe.whitelist()
def cron_sync_lead():
	india_mart_setting = frappe.get_doc("IndiaMart Setting","IndiaMart Setting")
	if not india_mart_setting.enabled:
		return
	try:
		sync_india_mart_lead(from_cron = 1)
	except Exception as e:
		frappe.log_error(frappe.get_traceback(), _("India Mart Sync Error"))

@frappe.whitelist()
def add_lead(lead_data):
	qtype_map = {'P' : 'Indiamart - Call', 'B' : 'Indiamart - Buy Lead', 'W' : 'Indiamart - Direct', 'BIZ' : 'Indiamart Catalogue', 'WA' : 'Indiamart - Whatsapp', 'V' : 'Indiamart - Buy Lead'}
	try:
		uid = lead_data.get("UNIQUE_QUERY_ID")
		if not uid:
			return
		if not frappe.db.exists("Lead", {"indiamart_uid": uid}):
			lead_data = dict(lead_data)
			title,lead_name,email_id,mobile_no,company_name,address_line1,city,state,note,custom_enq_for,indiamart_uid,custom_lead_gen_date,phone = [lead_data.get('SENDER_COMPANY') if lead_data.get('SENDER_COMPANY') else lead_data.get('SENDER_NAME'),lead_data.get("SENDER_NAME"),lead_data.get("SENDER_EMAIL"),(lead_data.get("SENDER_MOBILE") or "")[-10:],lead_data.get('SENDER_COMPANY'),lead_data.get('SENDER_ADDRESS'),lead_data.get('SENDER_CITY'),lead_data.get('SENDER_STATE'),lead_data.get('QUERY_MESSAGE'),lead_data.get('QUERY_PRODUCT_NAME'),lead_data.get('UNIQUE_QUERY_ID'),lead_data.get('QUERY_TIME'),(lead_data.get("SENDER_MOBILE_ALT") or "")[-10:]]
			doc = frappe.get_doc({
				'doctype' : "Lead",
				'title' : title,
				'lead_name' : lead_name,
				'first_name' : (lead_name or '').split(' ')[0] if ' ' in (lead_name or '') else (lead_name or ''),
				'last_name' : (lead_name or '').split(' ')[1] if ' ' in (lead_name or '') else '',
				'email_id' : email_id,
				'mobile_no' : mobile_no,
				'company_name' : company_name, #ok
					'city' : city, #ok
				'state' : state, #ok
				'notes' : [
					{
						'note' : note,
					}
					],
				'phone' : phone,
				'status' : 'Open',
				'utm_source' : qtype_map.get(lead_data.get("QUERY_TYPE"), "Indiamart - Direct"),
				'custom_enq_for': custom_enq_for,
				'custom_lead_gen_date' : custom_lead_gen_date,
				'indiamart_uid': indiamart_uid
			}).insert(ignore_permissions = True)
			return doc
	except Exception as e:
		frappe.log_error(frappe.get_traceback(), 'IndiaMART add_lead failed: %s' % lead_data.get('UNIQUE_QUERY_ID'))
