from langflow.custom.custom_component.component import Component
from langflow.inputs.inputs import BoolInput, DropdownInput, IntInput, MessageTextInput, SecretStrInput
from langflow.schema.data import Data
from langflow.schema.dataframe import DataFrame
from langflow.template.field.base import Output

from bs4 import BeautifulSoup
import requests
import json
import re
import time
import base64


class YandexSearchComponent(Component):
    display_name = "Yandex Search API"
    description = "**Yandex Web Search** returns first page web search results (up to 15 urls) with short answer"
    documentation = "https://yandex.cloud/ru/docs/search-api/operations/web-search#html_1"
    icon = "map-pin"


    inputs = [
        SecretStrInput(
            name="api_key",
            display_name="Yandex API Key",
            required=True,
            info="Your Yandex API key for service account.",
        ),
        MessageTextInput(
            name="query",
            display_name="Search Query",
            info="The search query you want to execute with Yandex.",
            tool_mode=True,
        ),
        IntInput(
            name="max_results",
            display_name="Max Results",
            info="The maximum number of search results to return, not greather than 15.",
            value=10,
            advanced=True,
        ),
        BoolInput(
            name="include_answer",
            display_name="Include Answer",
            info="Include a short answer to original query.",
            value=True,
            advanced=True,
        )
    ]

    outputs = [
        Output(display_name="DataFrame", name="dataframe", method="fetch_content_dataframe")
    ]

    def fetch_content(self) -> list[Data]:
        try:
            # output data
            data_results = []
            
            # send search request
            url = "https://searchapi.api.cloud.yandex.net/v2/web/searchAsync"
            header = {
                "Authorization": f"Api-Key {self.api_key}"
            }
            body = {
                "query": {
                  "searchType": "SEARCH_TYPE_RU",
                  "queryText": self.query,
                },
                "responseFormat": "FORMAT_HTML"
            }
            
            response = requests.post(
                url=url,
                headers=header,
                verify=False,
                data=json.dumps(body, ensure_ascii=False)
                )
                
            # wait until it will be done
            search_id = json.loads(response.text)['id']
            time.sleep(1)
            while True:
                response = requests.get(
                    url=f"https://operation.api.cloud.yandex.net/operations/{search_id}",
                    headers=header,
                    verify=False
                )
                done = json.loads(response.text).get('done', False)
                if not done:
                    time.sleep(0.001)
                else:
                    break
                    
            # get html data
            raw_data = json.loads(response.text)['response']['rawData']
            decoded = base64.b64decode(raw_data).decode('utf-8')
            soup = BeautifulSoup(decoded)
            
            # get short answer
            answer_elements = soup.find_all('div', {'class': 'FuturisMarkdown-Paragraph'})
            
            def extract_text(element):
                # drop <a>
                a_elements = element.find_all('a')
                for i in a_elements:
                    i.decompose()
            
                # extract and clean text
                text = element.get_text()
                text = re.sub(r'\xa0+', ' ', text)
                text = re.sub(r'\s+', ' ', text).strip()
            
                return text
            
            clean_texts = [extract_text(element) for element in answer_elements]
            clean_texts = [text for text in clean_texts if len(text) > 0]
            short_answer = '\n'.join(clean_texts)
            data_results.append(Data(text=short_answer))
            
            # get urls
            url_elements = soup.find_all('a', {'class': 'organic__url'})

            for element in url_elements[:self.max_results]:
                url = element.get('href', '')
                title = element.find('span').get_text()
                result_data = {
                    "url": url
                }

                data_results.append(Data(text=title, data=result_data))

        except ValueError as exc:
            error_message = f"Invalid response format: {exc}"
            return [Data(text=error_message, data={"error": error_message})]
        else:
            self.status = data_results
            return data_results
            

    def fetch_content_dataframe(self) -> DataFrame:
        data = self.fetch_content()
        return DataFrame(data)
